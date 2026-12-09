#!/usr/bin/env node
// Builds the seed prompt for a new T3 thread from its role.
// The text lives in assets/*.md, inside the first ```text fence of each file.
// This script only joins the blocks and fills the {{slot}} fields.
import { readFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const assets = join(here, 'assets');
const circleSkill = join(here, '..', 'circle-rule', 'SKILL.md');

const ROLES = ['owner-long', 'owner-oneshot', 'orch', 'build', 'fix', 'test',
  'review', 'diagnose', 'plan', 'audit', 'testbed'];
const SLOTS = ['title', 'project', 'machine', 'parent', 'task', 'done'];
const USAGE = `Usage: node seed.mjs --role <${ROLES.join('|')}>
  --title <text> --project <text> --machine <text> --parent <text>
  --task <text> --done <text> [--compare <thread title>] [--autoconnect]
  node seed.mjs --list
Role audit needs --compare. --autoconnect adds the AutoConnect add-on.`;

function fail(message) {
  console.error(`seed: ${message}`);
  process.exit(2);
}

// Returns the body of the first ```text fence in an asset file.
function block(path) {
  if (!existsSync(path)) fail(`missing file ${path}`);
  const match = readFileSync(path, 'utf8').match(/```text\n([\s\S]*?)\n```/);
  if (!match) fail(`no text block in ${path}`);
  return match[1];
}

function prefixOf(role) {
  const text = readFileSync(join(assets, 'roles', `${role}.md`), 'utf8');
  const match = text.match(/^Prefix: (\w+)$/m);
  if (!match) fail(`no Prefix line in roles/${role}.md`);
  return match[1];
}

function parse(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (!arg.startsWith('--')) fail(`unexpected argument ${arg}\n${USAGE}`);
    const key = arg.slice(2);
    if (key === 'autoconnect' || key === 'list' || key === 'help') {
      opts[key] = true;
      continue;
    }
    const value = argv[i + 1];
    if (value === undefined || value.startsWith('--')) fail(`--${key} needs a value`);
    opts[key] = value;
    i++;
  }
  return opts;
}

function fill(text, values) {
  return text.replace(/\{\{(\w+)\}\}/g, (whole, key) =>
    (key in values ? values[key] : whole));
}

function build(opts) {
  const role = opts.role;
  if (!ROLES.includes(role)) fail(`unknown role "${role}"\n${USAGE}`);
  const required = role === 'audit' ? [...SLOTS, 'compare'] : SLOTS;
  for (const slot of required) {
    if (!opts[slot] || !opts[slot].trim()) fail(`--${slot} is empty or missing`);
  }
  const prefix = prefixOf(role);
  if (!opts.title.startsWith(`${prefix}: `)) {
    fail(`role ${role} needs a title that starts "${prefix}: "`);
  }

  const values = { ...opts };
  values.circle = block(circleSkill);
  values.core = fill(block(join(assets, 'core.md')), values);
  values.role = fill(block(join(assets, 'roles', `${role}.md`)), values);
  values.addon = opts.autoconnect ? `\n${block(join(assets, 'autoconnect-add-on.md'))}` : '';

  const text = fill(block(join(assets, 'frame.md')), values).trimEnd();
  const left = text.match(/\{\{\w+\}\}/);
  if (left) fail(`unfilled slot ${left[0]}`);
  return `${text}\n`;
}

const opts = parse(process.argv.slice(2));
if (opts.help) {
  console.log(USAGE);
} else if (opts.list) {
  for (const role of ROLES) console.log(`${role}\t${prefixOf(role)}:`);
} else {
  process.stdout.write(build(opts));
}
