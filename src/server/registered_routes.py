"""Durable, opt-in dispatch to individually registered local Handover servers."""

from hashlib import sha256
from http import HTTPStatus
import json
from threading import Lock

from server.registered_dispatch import DispatchError, ID, RegisteredDispatch, matches, registration, unique_members
from server.registered_receipts import canonical


def open_registration(registry, journal, path, session, read_session, sessions):
    config = registration(path)
    if isinstance(config, dict) and config.get("schema") == "hub-handover-registration/3":
        return RegisteredRoutes(registry, journal, config, sessions)
    return RegisteredDispatch(registry, journal, config, session, read_session)


def digest(body):
    return sha256(canonical({k: v for k, v in body.items() if k != "requestId"}).encode()).hexdigest()


def failure(error):
    if str(error) == "receiver_unavailable":
        return "unavailable"
    if error.status in (401, 403):
        return "denied"
    return "conflict"


class RegisteredRoutes:
    """One explicitly named recipient per origin. No sessions in the registration or journal."""

    can_observe = True

    def __init__(self, registry, journal, config, sessions):
        if (config.keys() != {"schema", "projectId", "scope", "servers"}
                or not isinstance(config["servers"], list) or not 2 <= len(config["servers"]) <= 16):
            raise ValueError("Expected two to sixteen Handover servers")
        if isinstance(sessions, str):
            sessions = json.loads(sessions, object_pairs_hook=unique_members)
        if not isinstance(sessions, dict):
            raise ValueError("Handover needs separate staging and reading sessions for each recipient")
        self.journal = journal
        self.peers = {}
        self.lock = Lock()
        self.project = config["projectId"]
        self.scope = config["scope"]
        tokens, origins, policies = set(), set(), set()
        for row in config["servers"]:
            if type(row) is not dict or row.keys() != {"recipient", "origin", "policySha256"}:
                raise ValueError("Invalid Handover server")
            name = row["recipient"]
            if not matches(ID, name) or name in self.peers:
                raise ValueError("Use a unique recipient for each server")
            credentials = sessions.get(name)
            if (type(credentials) is not dict or credentials.keys() != {"stage", "read"}
                    or not credentials["read"]):
                raise ValueError("Missing Handover sessions")
            peer_config = dict(schema="hub-handover-registration/2", projectId=self.project, scope=self.scope,
                               origin=row["origin"], policySha256=row["policySha256"], recipients=[name])
            key = canonical([self.project, self.scope, name, row["origin"], row["policySha256"]])
            partition = "registered/" + sha256(key.encode()).hexdigest()
            peer = RegisteredDispatch(registry, journal, peer_config, credentials["stage"], credentials["read"],
                                      journal_key=partition)
            if (peer.origin in origins or peer.policy_digest in policies
                    or tokens.intersection(credentials.values())):
                raise ValueError("Each server needs a distinct origin, policy and sessions")
            origins.add(peer.origin)
            policies.add(peer.policy_digest)
            tokens.update(credentials.values())
            self.peers[name] = peer
        if sessions.keys() != self.peers.keys():
            raise ValueError("Session list differs from the registered recipients")
        self.partitions = {peer.journal_key: name for name, peer in self.peers.items()}
        self._bind()

    def _bind(self):
        with self.journal.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS registered_routes (
                project TEXT, scope TEXT, recipient TEXT, partition TEXT UNIQUE, observation TEXT,
                PRIMARY KEY(project,scope,recipient))""")
            db.execute("""CREATE TABLE IF NOT EXISTS registered_outbox (
                partition TEXT, transfer TEXT, digest TEXT NOT NULL, purpose TEXT NOT NULL,
                payload TEXT, state TEXT NOT NULL, PRIMARY KEY(partition,transfer))""")
            for key, name in self.partitions.items():
                db.execute("INSERT OR IGNORE INTO registered_routes VALUES (?,?,?,?,NULL)",
                           (self.project, self.scope, name, key))
            known = dict(db.execute("SELECT partition,recipient FROM registered_routes WHERE project=? AND scope=?",
                                    (self.project, self.scope)))
            if known != self.partitions:
                raise ValueError("Server assignments differ from the stored project. Check the original registration.")

            # A receipt and the final outbox update are separate commits. If the
            # process stopped between them, keep the receipt and retire its payload.
            for key in self.partitions:
                db.execute("""UPDATE registered_outbox SET state='staged',payload=NULL
                             WHERE partition=? AND payload IS NOT NULL AND transfer IN
                             (SELECT transfer_id FROM handover_stage_receipts
                              WHERE project_id=? AND scope=?)""", (key, key, self.scope))

    def peer(self, name):
        if not isinstance(name, str) or name not in self.peers:
            raise DispatchError(HTTPStatus.BAD_REQUEST, "unregistered_recipient")
        return self.peers[name]

    def dispatch(self, body, *, on_replay=None):
        names = body.get("recipients")
        if type(names) is not list or not 1 <= len(names) <= len(self.peers):
            raise DispatchError(400, "invalid_recipients")
        peers = {name: self.peer(name) for name in names if isinstance(name, str)}
        if len(peers) != len(names):
            raise DispatchError(400, "invalid_recipients")
        packet = {k: v for k, v in body.items() if k != "recipients"}
        with self.lock:
            for peer in peers.values():
                peer.prepare(packet)
            transfer = packet["transferId"]
            pin = digest(packet)
            payload = canonical(packet)
            # Commit all intended destinations before the first request. On a crash the
            # same operation can be resumed even if the first receipt was already recorded.
            with self.journal.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for peer in peers.values():
                    key = (peer.journal_key, transfer)
                    db.execute("INSERT OR IGNORE INTO registered_outbox VALUES (?,?,?,?,?,'pending')",
                               (*key, pin, packet["purpose"], payload))
                    if db.execute("SELECT digest FROM registered_outbox WHERE partition=? AND transfer=?",
                                  key).fetchone()[0] != pin:
                        raise DispatchError(409, "transfer_context_conflict")
            return {"recipients": {name: self._send(peer, transfer, on_replay) for name, peer in peers.items()}}

    def retry(self, name, transfer, *, on_replay=None):
        with self.lock:
            return {"recipients": {name: self._send(self.peer(name), transfer, on_replay)}}

    def _send(self, peer, transfer, on_replay=None):
        if not matches(ID, transfer):
            raise DispatchError(400, "invalid_transfer_id")
        key = (peer.journal_key, transfer)
        with self.journal.store.connect() as db:
            row = db.execute("SELECT digest,payload,state FROM registered_outbox WHERE partition=? AND transfer=?",
                             key).fetchone()
        if row is None:
            raise DispatchError(404, "transfer_not_in_journal")
        recorded = self.journal.staged(peer.journal_key, self.scope, transfer)
        if recorded:
            state = "staged"
            if on_replay:
                on_replay()
        else:
            if not row[1]:
                raise DispatchError(409, "missing_transfer_payload")
            packet = json.loads(row[1], object_pairs_hook=unique_members)
            if digest(packet) != row[0] or packet["transferId"] != transfer:
                raise DispatchError(409, "transfer_context_conflict")
            try:
                peer.dispatch(packet)
                state = "staged"
            except DispatchError as error:
                state = failure(error)
        with self.journal.store.connect() as db:
            db.execute("UPDATE registered_outbox SET state=?,payload=? WHERE partition=? AND transfer=?",
                       (state, None if state == "staged" else row[1], *key))
        return state

    def page(self, before):
        page = self.journal.page(self.project, self.scope, before, routes=self.partitions)
        with self.journal.store.connect() as db:
            page["pending"] = [
                dict(recipient=self.partitions[key], transferId=transfer, purpose=purpose, state=state)
                for key, transfer, purpose, state in db.execute("""
                    SELECT o.partition,o.transfer,o.purpose,o.state FROM registered_outbox o
                    JOIN registered_routes r ON o.partition=r.partition
                    LEFT JOIN handover_stage_receipts s ON s.project_id=o.partition AND s.transfer_id=o.transfer
                    WHERE r.project=? AND r.scope=? AND s.sequence IS NULL ORDER BY o.rowid
                """, (self.project, self.scope))]
        return page

    def observe_activation(self, transfer, name):
        return self.peer(name).observe_activation(transfer)

    def observe_delivery(self, recipient=None, *, on_issue=None):
        states = {}
        with self.lock:
            for name in ([recipient] if recipient is not None else self.peers):
                peer = self.peer(name)
                try:
                    state = peer.observe_delivery(name, on_issue=on_issue)["recipients"][name]
                except DispatchError as error:
                    state = failure(error)
                with self.journal.store.connect() as db:
                    # A later outage or malformed response must not undo a known revocation.
                    db.execute("BEGIN IMMEDIATE")
                    old = db.execute("SELECT observation FROM registered_routes WHERE partition=?",
                                     (peer.journal_key,)).fetchone()[0]
                    if old == "denied" and state in ("unavailable", "conflict"):
                        state = "denied"
                    db.execute("UPDATE registered_routes SET observation=? WHERE partition=?",
                               (state, peer.journal_key))
                states[name] = state
        return {"recipients": states}

    def deliveries(self):
        with self.lock:
            return self._visible_deliveries()

    def assignments(self, partition):
        """Refresh only this route. Return no history, decisions, files, or other destinations."""
        recipient = self.partitions[partition]
        heads = []
        state = self.observe_delivery(recipient, on_issue=heads.append)["recipients"][recipient]
        result = dict(projectId=self.project, scope=self.scope, deliveries=[])
        if state == "denied":
            raise DispatchError(403, "receiver_access_denied")
        if state in ("unavailable", "conflict"):
            raise DispatchError(503, "receiver_unavailable")
        if state != "issued":
            return result
        row, = heads
        release = row["issue"]["release"]
        documents = [{k: doc[k] for k in ("path", "objectId", "obligation", "dueAt", "status")}
                     for doc in row["documents"] if doc["status"] in ("pending", "returned")]
        if documents:
            title = {k: release[k] for k in ("releaseId", "releaseRevision", "recipientId")}
            result["deliveries"].append(dict(issue={"release": title}, documents=documents))
        return result

    def _visible_deliveries(self):
        with self.journal.store.connect() as db:
            states = dict(db.execute("""SELECT recipient,observation FROM registered_routes
                                        WHERE project=? AND scope=? AND observation IS NOT NULL""",
                                     (self.project, self.scope)))
        rows = [row for key, name in self.partitions.items() if states.get(name) != "denied"
                for row in self.journal.deliveries(key, self.scope)]
        return {"deliveries": rows, "recipients": states}
