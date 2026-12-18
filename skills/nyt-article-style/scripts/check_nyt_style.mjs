#!/usr/bin/env node
/**
 * NYT Editorial & Article Style Linter
 * Usage: node scripts/check_nyt_style.mjs <file-or-dir> [...]
 * Supports Markdown (.md) and HTML (.html) files.
 */

import fs from 'fs';
import path from 'path';

const args = process.argv.slice(2);
if (args.length === 0) {
  console.error('Usage: node check_nyt_style.mjs <file-or-dir> [...]');
  process.exit(2);
}

function collectFiles(targets) {
  const out = [];
  for (const t of targets) {
    const resolved = path.resolve(t);
    if (!fs.existsSync(resolved)) {
      console.error(`Path not found: ${t}`);
      process.exit(2);
    }
    const stat = fs.statSync(resolved);
    if (stat.isFile()) {
      out.push(resolved);
    } else if (stat.isDirectory()) {
      (function walk(dir) {
        for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
          if (e.name.startsWith('.') || e.name === 'node_modules') continue;
          const p = path.join(dir, e.name);
          if (e.isDirectory()) walk(p);
          else if (/\.(html|md)$/i.test(e.name)) out.push(p);
        }
      })(resolved);
    }
  }
  return out.sort();
}

function stripHtml(s) {
  return s
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&rsquo;|&#8217;/gi, "'")
    .replace(/&ldquo;|&rdquo;/gi, '"')
    .replace(/\s+/g, ' ')
    .trim();
}

function checkHeadingText(text) {
  // Remove safe abbreviations (vs., Dr., St., No., U.S., U.N.) before checking for sentence full stops
  const scrubbed = text
    .replace(/\b(?:vs|Dr|Mr|Mrs|Ms|St|No)\./gi, '')
    .replace(/\b(?:[A-Z]\.){2,}/g, '');
  const hasTrailingPeriod = /\.$/.test(scrubbed);
  const hasInternalSentenceStop = /(?<![0-9vV])\.\s+[A-Z]/.test(scrubbed);
  return { hasTrailingPeriod, hasInternalSentenceStop };
}

function lintFile(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  const raw = fs.readFileSync(filePath, 'utf8');
  const errors = [];
  const warnings = [];

  // 1. Zero em-dashes & spaced en-dashes (strip inline backticks in .md so entity docs do not false-flag)
  // Fenced code blocks in Markdown are code, not copy: blank them out but keep line numbers
  const scanText = ext === '.md' ? raw.replace(/```[\s\S]*?```/g, (m) => m.replace(/[^\n]/g, ' ')) : raw;
  const lines = scanText.split('\n');
  lines.forEach((line, idx) => {
    const ln = idx + 1;
    const scanLine = ext === '.md' ? line.replace(/`[^`]*`/g, 'CODE') : line;
    if (/\u2014/.test(scanLine)) errors.push(`L${ln}: em-dash (U+2014) found`);
    if (/ \u2013 /.test(scanLine)) errors.push(`L${ln}: spaced en-dash (U+2013) found`);
    if (/&mdash;|&#8212;|&#x2014;/i.test(scanLine)) errors.push(`L${ln}: HTML mdash entity found`);
  });

  if (ext === '.html') {
    // Strip scripts/styles for editorial prose scans
    const mainMatch = raw.match(/<main\b[\s\S]*?<\/main>/i);
    const scope = mainMatch ? mainMatch[0] : raw;

    // 2. H1 count & H1-H4 full stops + orphan unit warnings (headings built inside <script> templates are not checked)
    const markup = raw.replace(/<script[\s\S]*?<\/script>/gi, ' ').replace(/<style[\s\S]*?<\/style>/gi, ' ');
    const h1Count = (markup.match(/<h1\b/gi) || []).length;
    if (h1Count !== 1) errors.push(`Expected exactly 1 <h1>, found ${h1Count}`);

    for (const m of markup.matchAll(/<(h[1-4])\b[^>]*>([\s\S]*?)<\/\1>/gi)) {
      const tag = m[1].toLowerCase();
      const innerRaw = m[2];
      const text = stripHtml(innerRaw);
      const { hasTrailingPeriod, hasInternalSentenceStop } = checkHeadingText(text);
      if (hasTrailingPeriod || hasInternalSentenceStop) {
        errors.push(`<${tag}> contains full stop: "${text}"`);
      }
      if (/\d\s+(?:°C|°F|MW|GW|GL|ML|km|ha|full)\b/.test(innerRaw)) {
        warnings.push(`<${tag}> has breakable number+unit (consider &nbsp;): "${text}"`);
      }
    }

    // 3. Throwaway Figure N: / Table N: captions
    for (const m of scope.matchAll(/<(?:figcaption|caption|p)\b[^>]*>([\s\S]*?)<\/(?:figcaption|caption|p)>/gi)) {
      const t = stripHtml(m[1]);
      if (/^(?:Figure|Fig\.|Table)\s+\d+\s*:/i.test(t)) {
        errors.push(`Throwaway caption prefix ("Figure/Table N:"): "${t.slice(0, 80)}"`);
      }
    }

    // 4. Long prose paragraphs (> 95 words) & editorialized attribution verbs
    for (const m of scope.matchAll(/<p\b[^>]*>([\s\S]*?)<\/p>/gi)) {
      const t = stripHtml(m[1]);
      const words = t ? t.split(/\s+/).length : 0;
      if (words > 95) {
        warnings.push(`Long paragraph (${words} words; target <= 85): "${t.slice(0, 70)}..."`);
      }
    }
    const plain = stripHtml(scope);
    const edVerbs = plain.match(/\b(boasted|slammed|blasted|admitted|touted|hailed)\b/gi);
    if (edVerbs) {
      warnings.push(`Editorialized verb(s) found (${[...new Set(edVerbs.map(v => v.toLowerCase()))].join(', ')})`);
    }
  } else if (ext === '.md') {
    // Strip YAML frontmatter and fenced code blocks
    const body = raw
      .replace(/^---[\s\S]*?---\n?/, '')
      .replace(/```[\s\S]*?```/g, '');

    let h1Count = 0;
    const bodyLines = body.split('\n');
    bodyLines.forEach((line, idx) => {
      const hm = line.match(/^(#{1,4})\s+(.+)$/);
      if (hm) {
        const level = hm[1].length;
        const text = hm[2].replace(/[*_`~]/g, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').trim();
        if (level === 1) h1Count++;
        const { hasTrailingPeriod, hasInternalSentenceStop } = checkHeadingText(text);
        if (hasTrailingPeriod || hasInternalSentenceStop) {
          errors.push(`H${level} contains full stop: "${text}"`);
        }
        const words = text.split(/\s+/).length;
        if (level >= 2 && words > 11) {
          warnings.push(`Wordy H${level} (${words} words; target 3-7): "${text}"`);
        }
      }
      const cleanLine = line.replace(/^[*_]+|[*_]+$/g, '').trim();
      if (/^(?:Figure|Fig\.|Table)\s+\d+\s*:/i.test(cleanLine)) {
        errors.push(`Throwaway caption prefix ("Figure/Table N:"): "${cleanLine.slice(0, 80)}"`);
      }
    });
    if (h1Count !== 1) errors.push(`Expected exactly 1 H1 (# ), found ${h1Count}`);

    // Check paragraph lengths (skip headings, blockquotes, tables, lists, code)
    const blocks = body.split(/\n\s*\n/);
    for (const blk of blocks) {
      const trimmed = blk.trim();
      if (!trimmed || /^(?:[#>|\-*`]|\d+\.\s)/.test(trimmed)) continue;
      const words = trimmed.replace(/\s+/g, ' ').split(' ').length;
      if (words > 95) {
        warnings.push(`Long paragraph (${words} words; target <= 85): "${trimmed.slice(0, 70)}..."`);
      }
    }

    const edVerbs = body.match(/\b(boasted|slammed|blasted|admitted|touted|hailed|claimed)\b/gi);
    if (edVerbs) {
      warnings.push(`Editorialized attribution verb(s) found (${[...new Set(edVerbs.map(v => v.toLowerCase()))].join(', ')})`);
    }
  }

  return { errors, warnings };
}

const files = collectFiles(args);
let totalErrors = 0;
let totalWarnings = 0;

for (const f of files) {
  const { errors, warnings } = lintFile(f);
  totalErrors += errors.length;
  totalWarnings += warnings.length;
  if (errors.length || warnings.length) {
    console.log(`\n${f}`);
    for (const e of errors) console.log(`  [ERROR] ${e}`);
    for (const w of warnings) console.log(`  [WARN]  ${w}`);
  }
}

console.log(`\nChecked ${files.length} file(s): ${totalErrors} error(s), ${totalWarnings} warning(s).`);
process.exit(totalErrors > 0 ? 1 : 0);
