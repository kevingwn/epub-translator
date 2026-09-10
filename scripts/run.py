#!/usr/bin/env python3
"""
Drive the EPUB translation pipeline.

    run.py extract  book.epub          unpack, index ruby, emit chapter sources
    run.py status                      what is done and what is not
    run.py qa                          validate every translated chapter
    run.py fix      -c ch02            write a revision prompt for failed ids
    run.py apply                       write translated chapters into build/
    run.py metadata --title ... --creator ...   translate the OPF package metadata
    run.py assemble -o book.zh-TW.epub validate and repackage

Translation itself is not a step here: a subagent reads the whole book and
writes work/chapters/chNN.tsv. See .claude/agents/jp-zhtw.md.

source/ is never written to. Everything lands in build/, so any step can be
re-run and a dead run can be resumed.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from batch_translator import apply_translations, encode_tsv, load_translations  # noqa: E402
from epub_text import iter_translatable, parse  # noqa: E402
import qa_check  # noqa: E402
import ruby_index  # noqa: E402

NS = {
    'container': 'urn:oasis:names:tc:opendocument:xmlns:container',
    'opf': 'http://www.idpf.org/2007/opf',
}

# Files below this many paragraphs are front/back matter (cover, colophon,
# section title pages); they still get translated, just not as chapters.
CHAPTER_MIN_PARAGRAPHS = 20


class Work:
    def __init__(self, root='work'):
        self.root = root
        self.source = os.path.join(root, 'source')
        self.build = os.path.join(root, 'build')
        self.state_dir = os.path.join(root, 'state')
        self.chapters = os.path.join(root, 'chapters')
        self.state_path = os.path.join(self.state_dir, 'progress.json')

    def load(self):
        if not os.path.exists(self.state_path):
            raise SystemExit('No work directory at %s - run `extract` first.' % self.root)
        with open(self.state_path, encoding='utf-8') as f:
            return json.load(f)

    def save(self, state):
        os.makedirs(self.state_dir, exist_ok=True)
        tmp = self.state_path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.state_path)

    def chapter_path(self, cid, suffix):
        return os.path.join(self.chapters, '%s.%s' % (cid, suffix))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(65536), b''):
            h.update(block)
    return h.hexdigest()


def spine_files(source_dir):
    """XHTML paths in reading order, relative to source_dir."""
    container = os.path.join(source_dir, 'META-INF', 'container.xml')
    opf_rel = ET.parse(container).getroot().find(
        './/container:rootfile', NS).get('full-path')
    opf_dir = os.path.dirname(opf_rel)

    root = ET.parse(os.path.join(source_dir, opf_rel)).getroot()
    manifest = {
        item.get('id'): item.get('href')
        for item in root.find('opf:manifest', NS).findall('opf:item', NS)
        if item.get('media-type') == 'application/xhtml+xml'
    }

    out = []
    for itemref in root.find('opf:spine', NS).findall('opf:itemref', NS):
        href = manifest.get(itemref.get('idref'))
        if href:
            rel = os.path.normpath(os.path.join(opf_dir, href)) if opf_dir else href
            out.append(rel.replace(os.sep, '/'))
    return opf_rel, out


# ------------------------------------------------------------------ extract

def cmd_extract(args):
    work = Work(args.work)
    if os.path.exists(work.root) and not args.force:
        raise SystemExit('%s already exists - pass --force to start over.' % work.root)
    if os.path.exists(work.root):
        shutil.rmtree(work.root)

    os.makedirs(work.source, exist_ok=True)
    with zipfile.ZipFile(args.epub) as z:
        z.extractall(work.source)
    shutil.copytree(work.source, work.build)
    os.makedirs(work.chapters, exist_ok=True)

    opf_rel, files = spine_files(work.source)

    index = ruby_index.build_index(work.source)
    with open(os.path.join(work.root, 'ruby_index.json'), 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    chapters, total = {}, 0
    for order, rel in enumerate(files):
        path = os.path.join(work.source, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            soup = parse(f.read())
        rows = [(pid, text) for pid, _el, text in iter_translatable(soup)]
        if not rows:
            continue

        cid = 'ch%02d' % (len(chapters) + 1)
        with open(work.chapter_path(cid, 'src.tsv'), 'w', encoding='utf-8') as f:
            f.write(encode_tsv(rows))

        chapters[cid] = {
            'file': rel,
            'spine_order': order,
            'paragraphs': len(rows),
            'jp_chars': sum(len(t) for _, t in rows),
            'src_sha256': sha256(path),
            'status': 'pending',
            'attempts': 0,
        }
        total += len(rows)

    work.save({
        'epub': os.path.abspath(args.epub),
        'opf': opf_rel,
        'chapters': chapters,
        'total_paragraphs': total,
    })

    big = sum(1 for c in chapters.values()
              if c['paragraphs'] >= CHAPTER_MIN_PARAGRAPHS)
    print('Extracted %s' % args.epub)
    print('  %d files with text (%d substantial), %d paragraphs, %d JP characters'
          % (len(chapters), big, total,
             sum(c['jp_chars'] for c in chapters.values())))
    print('  %d ruby readings indexed (%d ateji candidates)'
          % (index['total_ruby'], index['ateji_candidates']))
    print('  sources: %s/chNN.src.tsv' % work.chapters)
    print('\nNext: launch the jp-zhtw subagent to write %s/chNN.tsv' % work.chapters)


# ------------------------------------------------------------------- status

def cmd_status(args):
    work = Work(args.work)
    state = work.load()
    chapters = state['chapters']

    print('%-6s %-28s %6s %8s  %s' % ('id', 'file', 'paras', 'chars', 'status'))
    print('-' * 72)
    done = 0
    for cid, info in sorted(chapters.items()):
        translated = os.path.exists(work.chapter_path(cid, 'tsv'))
        status = info['status']
        if translated and status == 'pending':
            status = 'translated'
        if status in ('qa_pass', 'applied'):
            done += info['paragraphs']
        print('%-6s %-28s %6d %8d  %s'
              % (cid, os.path.basename(info['file']), info['paragraphs'],
                 info['jp_chars'], status))

    total = state['total_paragraphs']
    print('-' * 72)
    print('%d/%d paragraphs through QA (%.0f%%)'
          % (done, total, 100 * done / total if total else 0))


# ----------------------------------------------------------------------- qa

def cmd_qa(args):
    work = Work(args.work)
    state = work.load()
    glossary = qa_check.load_glossary(os.path.join(work.root, 'glossary.json'))

    targets = [args.chapter] if args.chapter else sorted(state['chapters'])
    any_error = False

    for cid in targets:
        tsv = work.chapter_path(cid, 'tsv')
        if not os.path.exists(tsv):
            print('%-6s not translated yet' % cid)
            continue

        src = load_translations(work.chapter_path(cid, 'src.tsv'))
        tr = load_translations(tsv)
        pairs = {pid: (src.get(pid, ''), tr.get(pid, '')) for pid in set(src) | set(tr)}

        report = qa_check.run(pairs, glossary, cid)
        with open(work.chapter_path(cid, 'qa.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        errors = report['counts']['error']
        state['chapters'][cid]['status'] = 'qa_fail' if errors else 'qa_pass'
        state['chapters'][cid]['qa_errors'] = errors
        any_error = any_error or bool(errors)

        print('%-6s %5d paragraphs  %3d error(s) %3d warning(s)  ratio %.2f  %s'
              % (cid, report['checked'], errors, report['counts']['warning'],
                 report['metrics']['len_ratio_median'] or 0,
                 ' '.join('%s=%d' % kv for kv in
                          sorted(report['metrics']['codes'].items()))))

    work.save(state)
    sys.exit(2 if any_error else 0)


# ---------------------------------------------------------------------- fix

def cmd_fix(args):
    work = Work(args.work)
    state = work.load()
    cid = args.chapter

    qa_path = work.chapter_path(cid, 'qa.json')
    if not os.path.exists(qa_path):
        raise SystemExit('No QA report for %s - run `qa` first.' % cid)
    report = json.load(open(qa_path, encoding='utf-8'))

    failed = report['failed_ids']
    if not failed:
        print('%s has no failed paragraphs.' % cid)
        return

    src = load_translations(work.chapter_path(cid, 'src.tsv'))
    tr = load_translations(work.chapter_path(cid, 'tsv'))
    by_id = {}
    for f in report['findings']:
        if f['severity'] == 'error':
            by_id.setdefault(f['id'], []).append('%s: %s' % (f['code'], f['detail']))

    lines = [
        '# Revision request: %s' % cid,
        '',
        'These paragraphs failed validation. Re-translate only these ids and',
        'return `id<TAB>text` lines, nothing else. Neighbouring paragraphs are',
        'shown for context only - do not return them.',
        '',
    ]
    for pid in failed:
        lines.append('## id %d' % pid)
        for issue in by_id.get(pid, []):
            lines.append('- %s' % issue)
        for neighbour in (pid - 1, pid + 1):
            if neighbour in src and neighbour not in failed:
                lines.append('- context %d: %s' % (neighbour, tr.get(neighbour, '')))
        lines.append('')
        lines.append('source:   %s' % src.get(pid, ''))
        lines.append('previous: %s' % tr.get(pid, ''))
        lines.append('')

    out = work.chapter_path(cid, 'fix.md')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    state['chapters'][cid]['attempts'] += 1
    attempts = state['chapters'][cid]['attempts']
    if attempts > 2:
        state['chapters'][cid]['status'] = 'needs_human'
    work.save(state)

    print('Wrote %s (%d paragraph(s), attempt %d)' % (out, len(failed), attempts))
    if attempts > 2:
        print('  marked needs_human after %d attempts - review by hand' % attempts)


# -------------------------------------------------------------------- apply

def cmd_apply(args):
    work = Work(args.work)
    state = work.load()

    applied = 0
    for cid, info in sorted(state['chapters'].items()):
        tsv = work.chapter_path(cid, 'tsv')
        if not os.path.exists(tsv):
            continue
        if info['status'] == 'qa_fail' and not args.force:
            print('%-6s skipped (QA failed; --force to apply anyway)' % cid)
            continue

        result = apply_translations(
            os.path.join(work.source, info['file']),
            load_translations(tsv),
            os.path.join(work.build, info['file']),
        )
        state['chapters'][cid]['status'] = 'applied'
        applied += 1
        note = ''
        if result['missing_ids']:
            note = '  (%d untranslated)' % len(result['missing_ids'])
        print('%-6s %d/%d -> %s%s'
              % (cid, result['applied'], result['total'], info['file'], note))

    work.save(state)
    print('\nApplied %d chapter(s) into %s' % (applied, work.build))


# ----------------------------------------------------------------- metadata

def cmd_metadata(args):
    """Translate the OPF package metadata: title, author, language.

    The renderings come from the translator - it read the book and settled the
    author's name in work/glossary.json - so they are passed in rather than
    guessed here.
    """
    import metadata_translator

    work = Work(args.work)
    state = work.load()
    opf = os.path.join(work.build, state['opf'])

    ok = metadata_translator.translate_opf(
        opf, args.lang, args.title, args.creator, args.publisher)
    if not ok:
        raise SystemExit('Failed to update %s' % opf)

    print('Updated %s' % state['opf'])
    for label, value in [('title', args.title), ('creator', args.creator),
                         ('publisher', args.publisher), ('language', args.lang)]:
        if value:
            print('  %-10s %s' % (label, value))


# ----------------------------------------------------------------- assemble

def cmd_assemble(args):
    work = Work(args.work)
    state = work.load()

    opf_path = os.path.join(work.build, state['opf'])
    opf_dir = os.path.dirname(state['opf'])
    root = ET.parse(opf_path).getroot()

    wanted = ['mimetype', 'META-INF/container.xml']
    for item in root.find('opf:manifest', NS).findall('opf:item', NS):
        href = item.get('href')
        rel = os.path.normpath(os.path.join(opf_dir, href)) if opf_dir else href
        wanted.append(rel.replace(os.sep, '/'))
    wanted.append(state['opf'])

    missing = [r for r in wanted if not os.path.exists(os.path.join(work.build, r))]
    if missing:
        raise SystemExit('Missing from build tree: %s' % missing[:5])

    tmp = args.output + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as epub:
        # mimetype must come first and stay uncompressed.
        epub.write(os.path.join(work.build, 'mimetype'), 'mimetype',
                   compress_type=zipfile.ZIP_STORED)
        for rel in dict.fromkeys(wanted):
            if rel == 'mimetype':
                continue
            epub.write(os.path.join(work.build, rel), rel)
    os.replace(tmp, args.output)

    size = os.path.getsize(args.output)
    print('Wrote %s (%.1f MB, %d files)'
          % (args.output, size / 1048576, len(set(wanted))))


def main():
    parser = argparse.ArgumentParser(
        description='Drive the EPUB translation pipeline',
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument('-w', '--work', default='work', help='Work directory')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('extract', help='Unpack an EPUB and emit chapter sources')
    p.add_argument('epub')
    p.add_argument('--force', action='store_true', help='Overwrite an existing work dir')
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser('status', help='Show per-chapter progress')
    p.set_defaults(func=cmd_status)

    p = sub.add_parser('qa', help='Validate translated chapters')
    p.add_argument('-c', '--chapter', help='Only this chapter')
    p.set_defaults(func=cmd_qa)

    p = sub.add_parser('fix', help='Write a revision prompt for failed paragraphs')
    p.add_argument('-c', '--chapter', required=True)
    p.set_defaults(func=cmd_fix)

    p = sub.add_parser('apply', help='Write translations into the build tree')
    p.add_argument('--force', action='store_true', help='Apply even if QA failed')
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser('metadata', help='Translate OPF title, author and language')
    p.add_argument('--title')
    p.add_argument('--creator')
    p.add_argument('--publisher')
    p.add_argument('--lang', default='zh-TW')
    p.set_defaults(func=cmd_metadata)

    p = sub.add_parser('assemble', help='Repackage the build tree as an EPUB')
    p.add_argument('-o', '--output', required=True)
    p.set_defaults(func=cmd_assemble)

    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
