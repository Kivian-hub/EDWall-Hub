const moduleIds = new Set(["Standard", "Audit", "3D", "Handover"]);
const maxProjectBytes = 32 * 1024 * 1024;
const maxRecords = 100000;
const maxRoutes = 1000;
const maxFieldLength = 240;
// Strings encoded in files and launch links must round-trip without replacement.
const boundedText = (value, maximum) => typeof value === "string" &&
  value.length <= maximum && value.trim() && !/[\0\uD800-\uDFFF]/u.test(value);
const validText = value => boundedText(value, maxFieldLength);
const localized = (value) => validText(value?.en) && validText(value?.ru);
const unique = (values) => new Set(values).size === values.length;
const utc = (value) => typeof value === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value)
  && Number.isFinite(Date.parse(value)) && new Date(value).toISOString() === value.replace("Z", ".000Z");

function validate(data) {
  if (data?.schema !== "edwall.hub.demo/1") return false;
  const {project, modules, routes, records} = data;
  if (!project || ![project.id, project.revision, project.site, project.timezone].every(validText)
      || !localized(project.name) || !localized(project.scope)) return false;
  if (!Array.isArray(modules) || modules.length !== moduleIds.size || !modules.every((module) =>
    module && moduleIds.has(module.id) && ["Portable", "Server"].includes(module.edition)
    && (module.version === null || validText(module.version)) && typeof module.demoEntry === "boolean"
    && (!module.demoEntry || validText(module.version)))
    || !unique(modules.map(({id}) => id))) return false;
  if (!Array.isArray(records) || records.length > maxRecords
      || !Array.isArray(routes) || routes.length > maxRoutes) return false;
  if (!routes.every((route) =>
    route && [route.id, route.package, route.issued, route.operation, route.evidence].every(validText)
    && utc(route.at) && moduleIds.has(route.from) && moduleIds.has(route.to) && route.from !== route.to
    && ["applied", "pending", "unavailable"].includes(route.state)
    && (route.state === "applied" ? route.issued === route.applied : route.issued !== route.applied)
    && (route.applied === null ? route.receipt === null : validText(route.applied) && route.receipt
      && validText(route.receipt.id) && route.receipt.revision === route.applied && utc(route.receipt.at)))
    || !unique(routes.map(({operation}) => operation))) return false;
  return records.every((record) =>
    record && [record.tag, record.document, record.attribute, record.revision, record.evidence].every(validText)
    && localized(record.name) && moduleIds.has(record.module)
    && (record.equipment === undefined || validText(record.equipment))
    && (record.aliases === undefined || (Array.isArray(record.aliases) && record.aliases.length <= 16
      && record.aliases.every(validText) && unique(record.aliases))));
}

// Bound allocation before JSON.parse, including unexpected properties and arrays.
// A catalog record with a bilingual name needs four levels and eight commas.
function boundedStructure(text) {
  const containers = [];
  let separators = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      const start = i;
      let escaped = false;
      while (++i < text.length && text[i] !== '"') {
        if (text[i] === "\\") { escaped = true; i++; }
      }
      // JSON.parse retains only the final value of a repeated key. Check the
      // decoded key in its own object, never across different record rows.
      const keys = containers[containers.length - 1];
      if (keys) {
        let after = i + 1;
        while (after < text.length && /[ \r\n\t]/.test(text[after])) after++;
        if (text[after] === ":") {
          const key = escaped ? JSON.parse(text.slice(start, i + 1)) : text.slice(start + 1, i);
          if (keys.has(key)) return false;
          keys.add(key);
        }
      }
    } else if (c === "{" || c === "[") {
      if (containers.length === 8) return false;
      containers.push(c === "{" ? new Set() : null);
    } else if (c === "}" || c === "]") containers.pop();
    else if (c === "," && ++separators > 1500000) return false;
  }
  return true;
}

async function readProjectFile(file) {
  if (file.size > maxProjectBytes) return {error: "tooLarge"};
  const text = new TextDecoder("utf-8", {fatal: true}).decode(await file.arrayBuffer());
  if (!boundedStructure(text)) return {error: "invalid"};
  const data = JSON.parse(text);
  if (data?.records?.length > maxRecords || data?.routes?.length > maxRoutes) return {error: "tooLarge"};
  return validate(data) ? {data} : {error: "invalid"};
}

// Only verified catalog rows have source references. A project file cannot grant one.
const sourceRows = new WeakMap();
function sourceKeys(row) {
  const ref = sourceRows.get(row);
  return ref ? [ref.tag,ref.position,ref.instance,ref.document] : [];
}

// Suggestions never change key identity or establish a link between records.
function suggestRecords(records, query, limit = 8) {
  const fold = value => value.replace(/\s+/gu, "").toLowerCase();
  const needle = fold(query);
  if (!needle || query.length > maxFieldLength) return [];
  const choices = new Set();
  for (const row of records) {
    if ([row.tag, row.document, row.attribute, row.equipment ?? "", row.name.en, row.name.ru, ...(row.aliases ?? []), ...sourceKeys(row)]
        .some(value => fold(value).includes(needle))) choices.add(sourceRows.get(row)?.tag ?? row.tag);
    if (choices.size >= limit) break;
  }
  return [...choices];
}

function searchRecords(records, query) {
  if (!query) return records;
  if (query.length > maxFieldLength) return [];
  return records.filter(item => item.tag === query || item.document === query || item.attribute === query || item.equipment === query ||
    (sourceRows.has(item) && sourceKeys(item).includes(query)));
}
