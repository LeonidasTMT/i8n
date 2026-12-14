# -*- coding: utf-8 -*-
"""Re-flow story .txt so no rendered line exceeds MAXSEG half-width chars.

A "block" = run of consecutive lines each ending in [r]/[e1]/[e2].  The block's
words are collected in order and greedily re-wrapped at word boundaries so every
segment is <= MAXSEG.  Each segment is emitted on its own source line ending in
[r]; the final segment ends in the block's original final tag (r/e1/e2).

Blocks whose combined text is already <= MAXSEG are left byte-identical (the
author's short breaks, e.g. a lone speaker label, are preserved).
"""
import sys, os, re
sys.path.insert(0, r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis')
from xp3_extract import Xp3Archive
from xp3_pack import build_xp3

# Always source from the clean pre-reflow backup (original long lines, correct
# menus, speaker labels intact) so the tool is idempotent and never re-wraps
# already-mangled text.
CUR   = r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis\patchwork\patch_backup_before_r_fix.xp3'
KSDIR = r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis\patchwork\ks_patch'
STAGE = r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis\patchwork\reflow_stage'
OUT_T = r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis\patchwork\patch_new.xp3'
KS_NAMES = ['first.ks','_title.ks','_cgmode.ks','_exLoad.ks','_gvolume.ks','_macro.ks']
UI_NAMES = ['Menus.tjs','MainWindow.tjs','HistoryLayer.tjs','YesNoDialog.tjs']
UIDIR = r'C:\Users\User\Desktop\Games\tenshi_chijo\analysis\patchwork\ui_patch'

# Engine message-line capacity measured in-game: a 51-char rendered line
# survives intact, the 52nd char is engine-wrapped (which stranded a lone
# "." from an ellipsis). Cap here so the engine never has to wrap.
MAXSEG = 51
ENDTAG = re.compile(r'\[(r|e1|e2)\]$')
SPEAKER_PUNCT = set('.,!?:;-—…')

def _seg_text(line):
    return ENDTAG.sub('', line)

def _has_embedded(line):
    body = ENDTAG.sub('', line)
    return ('[' in body) or (']' in body)

def _is_speaker_first(block):
    if len(block) < 2:
        return False
    l0 = _seg_text(block[0]).strip()
    if not l0 or len(l0) > 25 or l0[-1] in SPEAKER_PUNCT:
        return False
    nxt = block[1].lstrip()
    return nxt.startswith('"') or nxt.startswith('(')

def _greedy(words, maxw):
    segs, cur = [], ''
    for w in words:
        cand = w if not cur else cur + ' ' + w
        if (not cur) or len(cand) <= maxw:
            cur = cand
        else:
            segs.append(cur); cur = w
    if cur:
        segs.append(cur)
    # orphan fix: never strand a one-word last line when the
    # previous line can spare a word and both still fit
    while len(segs) >= 2 and len(segs[-1].split()) == 1             and len(segs[-2].split()) >= 2:
        head, tail = segs[-2].rsplit(' ', 1)
        if len(head) <= maxw and len(tail + ' ' + segs[-1]) <= maxw:
            segs[-2] = head
            segs[-1] = tail + ' ' + segs[-1]
        else:
            break
    return segs

EMBED_RE = re.compile(r'(\[[^\]]*\])')

def _wrap_embedded(line):
    """Reflow a line containing inline [...] tags (e.g. [emb exp=...]).
    Tag tokens bind to the prose segment that follows them (or stand alone);
    prose is greedily packed to <= MAXSEG per segment; the line's original end
    tag (r/e1/e2) is kept on the LAST emitted segment, intermediate ones on [r].
    Lines already fitting pass through byte-identical.
    [link]...[endlink] regions are ATOMIC: a [r] inserted between them (or
    right after [link]) splits the clickable region across message lines and
    breaks KAG's choice pagination, so any line carrying a link tag is kept
    verbatim (KAG wraps long lines visually on its own)."""
    if '[link' in line or '[endlink' in line:
        return [line]
    m = ENDTAG.search(line)
    tag = m.group(1) if m else 'r'
    body = ENDTAG.sub('', line)
    toks = [t for t in EMBED_RE.split(body) if t != '']
    # items: (kind, value, glued_to_prev). For tags, value is the tag and
    # glued_to_prev marks the FIRST prose word that must attach without a space
    # (RAW like [emb exp=...]\'s has no space between tag and word).
    items = []
    for ti, tok in enumerate(toks):
        if EMBED_RE.fullmatch(tok):
            nxt = toks[ti + 1] if ti + 1 < len(toks) else ''
            glued = bool(nxt) and not nxt.startswith(' ') and not EMBED_RE.fullmatch(nxt)
            items.append(('tag', tok, glued))
        else:
            words = tok.split()
            lead = not tok.startswith(' ')  # run starts glued to a previous tag
            if words:
                for wi, w in enumerate(words):
                    items.append(('prose', w, lead and wi == 0))
            elif tok.strip() == '':
                pass
            else:
                items.append(('prose', tok, False))  # punctuation-only runs
    if not any(k == 'prose' for k, _, _ in items):
        return [line]
    lines_out, cur = [], []   # cur = list of (text, glued_to_prev) tokens
    pending = []              # tags waiting for the next prose segment
    def _rw(t):
        # name emb tags render as the player name, capped at 8 half-width
        # chars (ui_name length check); measure the cap, not the raw tag
        if t.startswith('[emb') and ('sf.name' in t or 'sf.fename' in t):
            return 8
        return len(t)
    def width(ws):
        total = 0
        for i, (txt, gl) in enumerate(ws):
            if i and not gl:
                total += 1
            total += _rw(txt)
        return total
    def flush(end_tag):
        if cur:
            s = ''
            for txt, gl in cur:
                if s and not gl:
                    s += ' '
                s += txt
            lines_out.append(s + '[' + end_tag + ']')
            del cur[:]
    for idx, (kind, v, gl) in enumerate(items):
        if kind == 'tag':
            # Inline macros wrap as ordinary (8-char) words, not as forced
            # line breaks -- merged EN lines keep macros mid-sentence.
            # Exception: an author [r] that lands on EN sentence-ending
            # punctuation is the author's dominant cadence (35.7% of JP [r]s
            # sit on 。！？) -- keep it as a hard break so EN keeps the
            # author's prosody where it fits; overflow still greedy-packs.
            if v == '[r]' and cur:
                # hard break on sentence-ending punctuation OR before a
                # dialogue/monologue start; mid-sentence commas pack free
                _nx = ''
                for _it in items[idx + 1:]:
                    if _it[0] == 'prose':
                        _nx = _it[1]
                        break
                if cur[-1][0][-1:] in ('.', '!', '?') or _nx.startswith(('"', '(')):
                    flush('r')
                    continue
            if cur:
                cur.append((v, False))
                if width(cur) > MAXSEG:
                    _t = cur.pop()
                    flush('r')
                    pending = [_t]
            else:
                pending.append((v, False))
            continue
        # prose run
        if pending:
            cur.extend(pending); pending.clear()
            if gl and cur:
                # re-mark first prose word as glued to the tag before it
                cur[-1] = (cur[-1][0], True)
        w = v
        if cur and width(cur + [(w, gl)]) > MAXSEG:
            # a tag must not dangle at line end when the glued prose word
            # bound to it overflows: carry the tag down with the word
            _carry = None
            if gl and cur[-1][0].startswith('['):
                _carry = cur.pop()
            flush('r')
            if _carry is not None:
                cur.append((_carry[0], False))
                gl = True
        cur.append((w, gl))
        # is there prose after this run?
        has_more = any(k == 'prose' for k, _, _ in items[idx + 1:])
        if not has_more:
            # last prose: keep original end tag, but flush first if pending tags
            if pending:
                flush('r')
                cur.extend(pending); pending.clear()
                if gl and cur:
                    cur[-1] = (cur[-1][0], True)
            flush(tag)
    if pending:  # tags after the last prose segment
        lines_out.extend(t for t, _ in pending)
    # rebalance: a stranded single-word tail line (<10 chars) pulls its last
    # word back from a long (>40) preceding line so wraps don't orphan it
    for _i in range(1, len(lines_out)):
        _a, _b = lines_out[_i - 1], lines_out[_i]
        _ma, _mb = ENDTAG.search(_a), ENDTAG.search(_b)
        if not _ma or not _mb:
            continue
        _ba, _bb = ENDTAG.sub('', _a).rstrip(), ENDTAG.sub('', _b).rstrip()
        if not _bb or len(_bb.split()) > 2 or len(_bb) >= 16 or len(_ba) <= 40:
            continue
        while len(_ba.split()) >= 3 and len(_bb.split()) <= 2 and len(_bb) < 16:
            _wa = _ba.rsplit(' ', 1)
            # never split inside an inline macro: '[emb exp="x"]'
            # contains a space; splitting leaves '[emb' at the line end
            # and the appended end tag fuses into a bogus '[emb[r]'
            if _wa[0].count('[') != _wa[0].count(']'):
                break
            _ba, _bb = _wa[0], _wa[1] + ' ' + _bb
        lines_out[_i - 1] = _ba + _ma.group(0)
        lines_out[_i] = _bb + _mb.group(0)
    if len(lines_out) == 1 and lines_out[0] == line:
        return [line]
    return lines_out

def reflow_text(text):
    """Re-wrap [r]/[e1]/[e2] blocks so each segment <= MAXSEG half-width chars.
    Idempotent: short blocks and embedded-bracket lines pass through unchanged.
    Returns (new_text, n_blocks_reflowed)."""
    lines = text.replace('\r\n', '\n').split('\n')
    trailing_nl = lines and lines[-1] == ''
    if trailing_nl:
        lines.pop()
    out, i, n, changed = [], 0, len(lines), 0
    while i < n:
        if ENDTAG.search(lines[i]):
            start, final = i, None
            while i < n and ENDTAG.search(lines[i]):
                _t = ENDTAG.search(lines[i]).group(1)
                final = _t; i += 1
                if _t in ('e1', 'e2'):
                    break  # message boundary: a block must not reflow across it
            block = lines[start:i]
            # partition the block at embedded-bracket lines: those get
            # per-line prose wrapping; plain runs reflow as one word stream
            if any(l.strip().startswith(';') for l in block):
                # KAG3 ';' opens a MULTI-LINE comment block: reflowing any
                # part of it would mangle live text into uncommented lines.
                # Pass the whole block through verbatim.
                out.extend(block); i = start + len(block)
                continue
            # EN-driven breaks (tenshi-chijo method): merge each message block
            # into one token stream so line breaks follow the English prose,
            # not the JP raw's original line structure. Name lines (speaker
            # macro or short speaker name before dialogue) stay standalone:
            # name on line 1, dialog on line 2. Link lines stay atomic.
            if len(block) > 1 and not any('[link' in l or '[endlink' in l for l in block):
                _final = 'r'
                for _l in block:
                    _m = ENDTAG.search(_l)
                    if _m:
                        _final = _m.group(1)
                def _name_line(idx):
                    body = _seg_text(block[idx]).strip()
                    if re.fullmatch(r'\[emb exp="sf\.[^"]+"\]', body):
                        return True
                    if not body or len(body) > 25 or body[-1] in SPEAKER_PUNCT:
                        return False
                    if idx + 1 < len(block):
                        nxt = _seg_text(block[idx + 1]).lstrip()
                        return nxt.startswith('"') or nxt.startswith('(')
                    return False
                _groups, _cur = [], []
                for _idx, _l in enumerate(block):
                    if _name_line(_idx):
                        if _cur:
                            _groups.append(_cur); _cur = []
                        _groups.append([_l])
                    else:
                        _cur.append(_l)
                if _cur:
                    _groups.append(_cur)
                for _gi, _g in enumerate(_groups):
                    if len(_g) == 1:
                        # single-line groups (name lines pass through
                        # verbatim via _wrap_embedded's no-prose rule)
                        # still need wrapping when over the margin
                        out.extend(_wrap_embedded(_g[0]))
                    else:
                        # keep intermediate end tags in the stream so the
                        # wrapper can honour author sentence-end breaks
                        _bodies = []
                        for _li, _l in enumerate(_g):
                            _m = ENDTAG.search(_l)
                            _body = ENDTAG.sub('', _l).rstrip()
                            # intermediate author [r] is only honoured as a
                            # hard break on sentence-ending punctuation; on a
                            # comma it would render as a stray mid-line break
                            if _li < len(_g) - 1 and _m:
                                _nx = _seg_text(_g[_li + 1]).lstrip()
                                if _body.rstrip()[-1:] in ('.', '!', '?') or _nx.startswith(('"', '(')):
                                    _body += '[' + _m.group(1) + ']'
                            _bodies.append(_body)
                        _tag = _final if _gi == len(_groups) - 1 else 'r'
                        _merged = ' '.join(_bodies) + '[' + _tag + ']'
                        out.extend(_wrap_embedded(_merged))
                changed += 1
                i = start + len(block)
                continue
            runs, cur = [], []
            for l in block:
                if _has_embedded(l):
                    if cur:
                        runs.append(('plain', cur)); cur = []
                    runs.append(('emb', [l]))
                else:
                    cur.append(l)
            if cur:
                runs.append(('plain', cur))
            first_plain_done = False
            for _ri, (kind, rl) in enumerate(runs):
                # Only the block's LAST run may carry the block-final end tag
                # (e2/e1). An intermediate split plain-run must close with [r],
                # else a mid-message [e2] is injected and KAG pages early.
                _last_run = (_ri == len(runs) - 1)
                if kind == 'emb':
                    out.extend(_wrap_embedded(rl[0])); changed += 1
                    continue
                prefix, rest = [], rl
                if not first_plain_done and _is_speaker_first(rl):
                    prefix, rest = [rl[0]], rl[1:]
                first_plain_done = True
                if max((len(_seg_text(l).rstrip()) for l in rest), default=0) > MAXSEG:
                    words = []
                    for l in rest:
                        words.extend(_seg_text(l).split())
                    segs = _greedy(words, MAXSEG)
                    _tail = final if _last_run else 'r'
                    newrest = [s + '[' + (_tail if k == len(segs) - 1 else 'r') + ']'
                               for k, s in enumerate(segs)]
                    out.extend(prefix); out.extend(newrest); changed += 1
                else:
                    out.extend(prefix); out.extend(rest)
        else:
            out.append(lines[i]); i += 1
    # short-line merge pass: a stranded short line cannot merge upward
    # (the previous line is already at the margin) but it can absorb the
    # next line when both are plain prose in the same message and the pair
    # still fits on one line
    def _bt(l):
        m = ENDTAG.search(l)
        return ENDTAG.sub('', l).rstrip(), (m.group(1) if m else None)
    merged = []
    for l in out:
        if merged:
            pb, pt = _bt(merged[-1]); cb, ct = _bt(l)
            if (pt == 'r' and pb and cb and ct and len(pb) + 1 + len(cb) <= MAXSEG
                    and not merged[-1].lstrip().startswith((';', '*', '@'))
                    and not l.lstrip().startswith((';', '*', '@', '"', '('))
                    and '[link' not in merged[-1] and '[link' not in l):
                merged[-1] = pb + ' ' + cb + '[' + ct + ']'
                continue
        merged.append(l)
    out = merged
    res = '\n'.join(out)
    if trailing_nl:
        res += '\n'
    return res, changed

seg_text = _seg_text
has_embedded_brackets = _has_embedded


def main(which):
    os.makedirs(STAGE, exist_ok=True)
    arc = Xp3Archive(CUR)
    pb = {f['name']: f for f in arc.files}
    story = sorted([f['name'] for f in arc.files if f['name'].endswith('.txt')])
    assert len(story) == 14
    if which is None:
        which = set(story)

    files = []
    total_changed = 0
    for name in story:
        raw = arc.extract_file(pb[name])
        text = apply_fixes(raw.decode('cp932'))
        lp = os.path.join(STAGE, name)
        if name in which:
            newtext, ch = reflow_text(text)
            total_changed += ch
            print('%s : re-flowed %d block(s)' % (name, ch))
        else:
            newtext = text
        blob = newtext.encode('cp932')  # must be CP932-encodable
        with open(lp, 'wb') as fh:
            fh.write(blob)
        files.append((name, lp))

    for ks in KS_NAMES:
        lp = os.path.join(KSDIR, ks)
        assert os.path.isfile(lp), 'missing ' + lp
        files.append((ks, lp))

    for ui in UI_NAMES:
        lp = os.path.join(UIDIR, ui)
        assert os.path.isfile(lp), 'missing ' + lp
        files.append((ui, lp))

    assert len(files) == 24
    ents = build_xp3(files, OUT_T)
    print('built', OUT_T, 'entries=%d' % len(ents))

    # verify: names, CP932 decode, no segment over MAXSEG, final tags preserved
    v = Xp3Archive(OUT_T)
    vn = sorted(f['name'] for f in v.files)
    assert vn == sorted(story + KS_NAMES + UI_NAMES), 'entry mismatch'
    for f in v.files:
        v.extract_file(f).decode('cp932')  # every entry must be valid CP932
    for f in v.files:
        if not f['name'].endswith('.txt'):
            continue
        t = v.extract_file(f).decode('cp932')  # CP932 decode check
        ls = t.replace('\r\n', '\n').replace('\r', '\n').split('\n')
        if ls and ls[-1] == '':
            ls.pop()
        enforce = f['name'] in which
        for l in ls:
            m = ENDTAG.search(l)
            if m and enforce:
                if has_embedded_brackets(l):   # [link]/[endlink]/cmds: not rendered prose
                    continue
                seg = seg_text(l).rstrip()
                assert len(seg) <= MAXSEG, '%s segment over %d: %r' % (f['name'], MAXSEG, seg[:60])
    print('VERIFIED: 24 entries (14 txt + 6 ks + 4 tjs), all CP932 ok; re-flowed scenes all segments <= %d' % MAXSEG)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'ALL':
        which = None
    elif len(sys.argv) > 1:
        which = set(sys.argv[1].split(','))
    else:
        which = set()
    main(which)
