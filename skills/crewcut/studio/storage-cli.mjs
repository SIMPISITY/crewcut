// Storage from the shell:
//   node storage-cli.mjs --project <id>|--all --level cleanup|raw|final-only [--dry-run] [--json]
//   node storage-cli.mjs [--json]            (report only)
// Everything removed goes to the Recycle Bin (Windows) or the Trash (macOS, Linux); nothing is hard-deleted.
import { storageReport, cleanStorage, LEVELS, TRASH_NAME } from "./lib/storage.mjs";
import { humanBytes } from "./lib/util.mjs";

const args = process.argv.slice(2);
const has = (f) => args.includes(f);
const val = (f) => {
  const i = args.indexOf(f);
  return i >= 0 ? args[i + 1] : undefined;
};

function usage(code) {
  console.log("Usage: node storage-cli.mjs --project <id>|--all --level cleanup|raw|final-only [--dry-run] [--json]");
  console.log("       node storage-cli.mjs [--json]   (sizes only)");
  process.exit(code);
}

if (has("--help") || has("-h")) usage(0);
const json = has("--json");
const level = val("--level");
const scope = has("--all") ? "all" : val("--project");

try {
  if (!level) {
    const r = storageReport();
    if (json) console.log(JSON.stringify(r, null, 2));
    else {
      console.log(`Drive: ${humanBytes(r.drive.used)} of ${humanBytes(r.drive.total)} used (${r.root})`);
      for (const p of r.projects) {
        console.log(
          `${p.id.padEnd(32)} total ${humanBytes(p.bytes.total).padStart(9)}  raw ${humanBytes(p.bytes.raw).padStart(9)}  final ${humanBytes(p.bytes.final).padStart(9)}  working ${humanBytes(p.bytes.working).padStart(9)}  | frees: cleanup ${humanBytes(p.frees.cleanup.bytes)}, raw ${humanBytes(p.frees.raw.bytes)}, final-only ${humanBytes(p.frees["final-only"].bytes)}`,
        );
      }
    }
    process.exit(0);
  }
  if (!LEVELS[level] || !scope) usage(2);
  const r = cleanStorage(scope, level, { dryRun: has("--dry-run") });
  if (json) console.log(JSON.stringify(r, null, 2));
  else if (r.dry_run) {
    console.log(`Dry run, ${LEVELS[level].label} on ${scope}: ${r.files} file(s), ${humanBytes(r.bytes)} would go to the ${TRASH_NAME}.`);
    for (const p of r.projects) for (const f of p.files) console.log(`  ${p.id}/${f.path}  ${humanBytes(f.bytes)}`);
  } else {
    console.log(`${LEVELS[level].label} on ${scope}: ${r.files} file(s), ${humanBytes(r.freed_bytes)} moved to the ${TRASH_NAME}.`);
    for (const f of r.failed) console.log(`  failed: ${f.path}: ${f.error}`);
  }
} catch (e) {
  if (json) console.log(JSON.stringify({ error: e.message }));
  else console.error(e.message);
  process.exit(1);
}
