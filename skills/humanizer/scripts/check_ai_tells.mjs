#!/usr/bin/env node
/**
 * Humanizer checker: flags phrasing that reads as machine-written.
 * Usage: node scripts/check_ai_tells.mjs <file-or-dir> [...]
 * Reads .md, .html, .htm and .txt. Skips code blocks, inline code, <script> and <style>.
 * Exit code 1 when any error is found.
 */

import fs from 'fs';
import path from 'path';

const args = process.argv.slice(2);
if (args.length === 0) {
  console.error('Usage: node check_ai_tells.mjs <file-or-dir> [...]');
  process.exit(2);
}

const EXT = /\.(md|html?|txt)$/i;

function collectFiles(targets) {
  const out = [];
  for (const t of targets) {
    const p = path.resolve(t);
    if (!fs.existsSync(p)) {
      console.error(`Path not found: ${t}`);
      process.exit(2);
    }
    if (fs.statSync(p).isFile()) out.push(p);
    else (function walk(dir) {
      for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
        if (e.name.startsWith('.') || e.name === 'node_modules') continue;
        const q = path.join(dir, e.name);
        if (e.isDirectory()) walk(q);
        else if (EXT.test(e.name)) out.push(q);
      }
    })(p);
  }
  return out.sort();
}

// Blank a match but keep its newlines, so line numbers stay true.
const blank = (m) => m.replace(/[^\n]/g, ' ');

function proseOf(raw, ext) {
  let s = raw;
  if (ext === '.md') {
    s = s.replace(/^---\n[\s\S]*?\n---\n/, blank)
      .replace(/```[\s\S]*?```/g, blank)
      .replace(/`[^`\n]*`/g, blank);
  } else if (ext === '.html' || ext === '.htm') {
    s = s.replace(/<script[\s\S]*?<\/script>/gi, blank)
      .replace(/<style[\s\S]*?<\/style>/gi, blank)
      .replace(/<(pre|code)\b[\s\S]*?<\/\1>/gi, blank)
      .replace(/<!--[\s\S]*?-->/g, blank)
      // keep alt, title and meta content text, which readers and search engines see
      .replace(/<[^>]*?\b(?:alt|title|content|aria-label)="([^"]*)"[^>]*>/gi, (m, v) => ' ' + v.replace(/\n/g, ' ') + ' ' + '\n'.repeat((m.match(/\n/g) || []).length))
      .replace(/<[^>]+>/g, blank)
      .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&rsquo;|&#8217;/g, "'");
  }
  return s;
}

const w = (list) => new RegExp(`\\b(?:${list.join('|')})\\b`, 'gi');

const ERRORS = [
  ['em-dash (U+2014)', /—|&mdash;|&#8212;|&#x2014;/g],
  ['spaced en-dash (U+2013)', / – /g],
  ['reveal construction', /\b(?:it|this|that)(?:['’]s| is| was) not\b[^.;!?\n]{1,60}?[,;.]\s*(?:it|this|that)(?:['’]s| is| was)\b/gi],
  ['reveal construction', /\b(?:it|this|that) (?:isn['’]t|wasn['’]t)\b[^.;!?\n]{1,60}?[,;.]\s*(?:it|this|that)(?:['’]s| is| was)\b/gi],
  ['reveal construction', /\bnot (?:just|only|merely) [^.;!?\n]{1,60}?,? but (?:also )?/gi],
  ['throat-clearing opener', /\b(?:in today['’]s [a-z -]*?(?:world|landscape|age|era)|in an (?:era|age) of|at its core|it(?:['’]s| is) (?:worth noting|important to note|worth mentioning)|let['’]s dive in|let us dive in|in the ever[- ](?:evolving|changing))\b/gi],
  ['tidy closer', /\b(?:in conclusion|to sum up|in summary|the bottom line is|the future is bright|only time will tell)\b/gi],
  ['chatbot residue', /\b(?:great question|certainly!|i hope this helps|here['’]s a (?:breakdown|quick overview)|feel free to|as an ai)\b/gi],
];

const WARNINGS = [
  ['inflated significance', /\b(?:stands? as a testament|a testament to|plays? an? (?:pivotal|vital|crucial|key) role|underscores? the (?:importance|need)|marks? a (?:turning point|pivotal moment)|rich tapestry|tapestry of|(?:evolving|ever-changing) landscape|in the realm of)\b/gi],
  ['copula dodging', /\b(?:serves as|stands as|functions as|boasts)\b/gi],
  ['promotional adjective', w(['seamless(?:ly)?', 'robust', 'cutting-edge', 'revolutionary', 'game-?changing', 'world-class', 'best-in-class', 'state-of-the-art', 'vibrant', 'nestled', 'breathtaking', 'unparalleled', 'unmatched', 'groundbreaking'])],
  ['corporate verb', w(['leverag(?:e|es|ed|ing)', 'utiliz(?:e|es|ed|ing)', 'empower(?:s|ed|ing)?', 'unlock(?:s|ed|ing)?', 'streamlin(?:e|es|ed|ing)', 'foster(?:s|ed|ing)?', 'harness(?:es|ed|ing)?', 'elevat(?:e|es|ed|ing)', 'facilitat(?:e|es|ed|ing)', 'delv(?:e|es|ed|ing)', 'synerg(?:y|ies)', 'holistic'])],
  ['stacked hedge', /\b(?:may|might|could) (?:potentially|possibly|perhaps)\b|\barguably somewhat\b/gi],
  ['participle tail', /,\s(?:highlighting|underscoring|showcasing|reflecting|emphasizing|emphasising|demonstrating|signaling|signalling)\s(?:its|their|the|a|how)\b/gi],
  ['vague attribution', /\b(?:experts (?:say|agree|believe)|studies (?:show|suggest)|many (?:believe|argue)|it is widely (?:recognized|recognised|accepted|believed))\b/gi],
];

function lint(file) {
  const ext = path.extname(file).toLowerCase();
  const text = proseOf(fs.readFileSync(file, 'utf8'), ext);
  const lines = text.split('\n');
  const errors = [], warnings = [];
  lines.forEach((line, i) => {
    for (const [label, rx] of ERRORS) {
      for (const m of line.matchAll(rx)) errors.push(`L${i + 1}: ${label}: "${m[0].trim().slice(0, 70)}"`);
    }
    for (const [label, rx] of WARNINGS) {
      for (const m of line.matchAll(rx)) warnings.push(`L${i + 1}: ${label}: "${m[0].trim().slice(0, 70)}"`);
    }
  });
  if (ext === '.md') {
    // a run of three or more list items that all open with a bold label
    let run = 0;
    lines.forEach((line, i) => {
      if (/^\s*[-*]\s+\*\*[^*]+:\*\*|^\s*[-*]\s+\*\*[^*]+\*\*:/.test(line)) {
        run++;
        if (run === 4) warnings.push(`L${i + 1}: four list items in a row open with a bold label; consider plain sentences`);
      } else if (line.trim()) run = 0;
    });
  }
  return { errors, warnings };
}

let nErr = 0, nWarn = 0;
const files = collectFiles(args);
for (const f of files) {
  const { errors, warnings } = lint(f);
  nErr += errors.length;
  nWarn += warnings.length;
  if (errors.length || warnings.length) {
    console.log(`\n${f}`);
    for (const e of errors) console.log(`  [ERROR] ${e}`);
    for (const x of warnings) console.log(`  [WARN]  ${x}`);
  }
}
console.log(`\nChecked ${files.length} file(s): ${nErr} error(s), ${nWarn} warning(s).`);
process.exit(nErr > 0 ? 1 : 0);
