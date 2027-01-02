"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const pins = require("../src/portable/portable-releases.json");
const hash = bytes => createHash("sha256").update(bytes).digest("hex");

// Trust anchors are maintained outside the extracted tree. Never discover
// entry points or digests from editable project data.
const releases = {
  "051a0b34ea6758b888423d4fd6db77fcebda7ef900db71c1bfbce5faff64ba3f": "Workflow", // Register cards in Edge, previous
  "ecd9f5bdde6787d4496a2a57ef803abd55897e8fd844f535f15e1a472c245452": "Workflow", // Register cards in Edge, previous-maintenance
  "d2440fcf3afc60c21f8c03501abadd745bdfd653aeebabb519c47a884d08efef": "Workflow", // Register cards in Edge, current
  "9dd79e6f5f579bcdc8c65dda4a210d1b9b7fb01a9d2dcff7a2af1f858978ef02": "Spatial Studio", // Register cards in Edge, spatial
  "74c0bdc2e82975b9f7ea8ce05d81085f02bac7f86b164292e46dd4ae0bcb2e79": "Workflow", // Recovery keyboard focus, previous
  "ef6fd08117d1fa6fd980fe1c2e76269485a8b60ce90a471df7828eae68b83451": "Workflow", // Recovery keyboard focus, previous-maintenance
  "50f8db56635fa8784aa5e9b26340376190200a6d5fb65b3c26d5158bdd6c0dad": "Workflow", // Recovery keyboard focus, current
  "cb6f0d9d5900dee2adf75ce22341b694fe76d2605ea7c133f1c96063cdac4fa4": "Spatial Studio", // Recovery keyboard focus, spatial
  "2e4fa5e188a383bb90c1e847d38b1fc23fc62a9d45efab61eeb68f50fa2b1efc": "Spatial Studio", // Spatial Studio 2027.01.02.2
  "350d8a5ed5ffe94bfbfee3d4a2e3a85744748072b5bc5c143dac982722c6d168": "Spatial Studio", // HTML only
  // Spatial Studio launches the same pinned Portable applications from the new Hub.
  "079322d1476a81e741564a7cdd5db5237919c0d7fe72612eef8475778c681975": "Workflow", // current
  "572aea9e0ddb1dd858b478c429285a7795a2b06fa85c4eda8f81146ffaed443b": "Workflow", // previous-maintenance
  "cf32150cf0cf4b3d0f7055860e73287d2c55733d1e95652ac944028128ab4170": "Workflow", // previous
  // Verified workflow suites with the revised PDF document cards and local reports.
  "cfd0dd2df6571a1203e3cf6046d43ef216755e4556221836f4fba24a0786f632": "Workflow", // current
  "4cbb55409746c0c7f2f47014c0d89792f836684890d0dc9d79105a430858be96": "Workflow", // previous-maintenance
  "131e4c93fe2a7e12f3887f07e852f3835b755646e5b09e2e78e24e2c31806fbc": "Workflow", // previous
  "c3062c1761c7ba3d49a8f76bddfc96ca43534d5163ef1ce19aedd7d10e4d330c": "Portable",
  "3c1699daad4b55d95f3e694dcff72744e15b90c4d63be1969ade0b3261ba87cc": "Workflow",
  "56111892a6c8fa61bc937d6cbcb9acd9d329164c5d862f461aeed2ac9104782b": "Workflow",
  "41a0c0f1cdc9f80c484e2c44712a593d07f2d27556be235d8714152436279955": "Workflow",
  "3a0560e66830e09659ca8b84fb3e5300d0449cd1d8285661f69776e5c176db56": "Workflow",
  "4b26d0a0b6db1f8bd11bc6b653dff179db8d761335a657132930e448a154afcb": "Portable",
  "bebdca6c4cce4dccca1246d2dae3c93d03b6143254cf185eeabb613be51b8a99": "Workflow",
  "fda120c97132cbb085167cb996aa5ab37128454b908d46bc59c6cde7b5052a45": "Portable",
  "be654fd305951db42b54f088b334d563660ef33bde4f055d3d02b9b18d5dac81": "Workflow",
  "2c32174fbd4c387906a4064dfdfbc6b4fc89518661f09bbe79c2822ffa5475f5": "Workflow",
  "dbea8f83d155b96f2dc448c325f46f892b557eaa1d42593ff4321a77c2975cb1": "Portable",
  "3a8798aa29f3158f65a13cdc4c43cd86cb40f1de33c7d764e71990b29c76f845": "Workflow",
  "28130ea94c7d74e56ed72d9148697a4160e4c34d25a3f37d4cb776f344d2362b": "Workflow",
  "6613a5a1ab9b02a8cbbd3cbc662816eb849b327a34b70a014e96eacda78990a0": "Portable",
  "4d426f37bb83fddd7fea66c6425a78cf32190972cc7e1c58325588913246dde6": "Workflow",
  "8d34ddf5a3afa0f2c03dc6252769b66354c446d5278c7be7b4fbb7627b79370d": "Portable",
  "555061b294462831cd139d4bc8f458efeb842388784ffba74ab74beebbe492e9": "Workflow",
  "e293df1ba8667619bd09be41a15fd8b1469cc63b518cb4dce64e8052d11c3588": "Portable",
  "66965207bfa649fa7820fd585c0dfbb8f1aee89a14792cefeb87687cbf5825bc": "Workflow",
  "794c9769f3c947ec6b027e3684bcfa1092f45dd4829b28ee3a5b1bfd923a941a": "Portable",
  "724c25aea846ba6e6fbcc32d4e688404a83fe9d138a98b93852b7c3dc74a4ea7": "Workflow",
  "ee039035cb5a84f4351ab8789c5c745fcc41526f1f4d3ac62c589251f08ad981": "Portable",
  "c76bc1f6a8866773d8941013af17bb0ec49aac88ca150c78bc523530e3df502b": "Workflow",
  "8afa14c1a3d8e4c2820d151afbf187381469153763d8036765422a47f095d31a": "Workflow",
  "2146ee58d13c5e4ddc62e4d2e6d61872b46bfd47f9456366a80bd18a2b0deb69": "Archive",
  "4e03a7fb6784538d093ce9a3ee6fc5814b92ef09cee05d238aee9249150fe37b": "Workflow",
  "eb54d47df3be135ba07037b8a895fa6d803c707197dd7e2d0067aef80821960d": "Portable",
  "a81d4f327c002ce1b1f36cd2d95665c75c2f8d295df7e275263d629d7e8ffaad": "Test"
};

function readInventory(root, expected) {
  const listing = path.join(root, "FILES.sha256");
  assert(fs.lstatSync(listing).isFile(), "Expected a regular inventory");
  const bytes = fs.readFileSync(listing);
  const channel = expected[hash(bytes)];
  assert(channel, "Unrecognized Suite inventory");
  const remaining = new Map();
  for (const line of bytes.toString("utf8").replace(/\r?\n$/, "").split(/\r?\n/)) {
    const match = /^([0-9a-f]{64})  (.+)$/.exec(line);
    assert(match && !/[\\:\0]/.test(match[2]) &&
      !match[2].split("/").some(p => ["", ".", ".."].includes(p)), "Invalid inventory path");
    assert(!remaining.has(match[2]), "Duplicate inventory path");
    remaining.set(match[2], match[1]);
  }
  const files = new Set(remaining.keys());
  function inspect(prefix) {
    for (const entry of fs.readdirSync(path.join(root, prefix), {withFileTypes: true})) {
      const name = prefix + entry.name;
      if (name === "FILES.sha256") continue;
      if (entry.isDirectory()) inspect(name + "/");
      else {
        assert(entry.isFile() && remaining.has(name), "Unexpected Suite file " + name);
        assert.equal(hash(fs.readFileSync(path.join(root, name))), remaining.get(name), "Digest mismatch " + name);
        remaining.delete(name);
      }
    }
  }
  inspect("");
  assert.equal(remaining.size, 0, "Missing Suite file " + remaining.keys().next().value);
  return {channel, files};
}

function verifySuite(root) {
  const {channel, files} = readInventory(root, releases);
  const apps = structuredClone(pins);
  if (channel === "Spatial Studio") Object.defineProperty(apps, "spatial", {value: true});
  if (channel === "Test") {
    assert(!files.has("applications.json"));
    apps.Audit.entry = "Portable/Audit-Portable.html";
  } else if (channel === "Archive") {
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(root, "applications.json"))), pins);
  }
  for (const name of ["EDWall.html", ...Object.keys(apps).map(id => "Apps/" + id + "/" + apps[id].entry)]) {
    assert(files.has(name), "Missing launch target " + name);
  }
  console.log(channel, files.size, "verified Suite files");
  return apps;
}
module.exports = {verifySuite, readInventory};
