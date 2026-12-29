"""A tiny GSUB assembler.

fontTools can build GSUB tables, but chessfont relies on something it has no
vocabulary for: thousands of entries in the LookupList that all point at the
same few Lookup tables. So we write the bytes ourselves.

Glyphs are plain integer ids and "coverages" are any iterable of ids.
"""
import struct
from functools import lru_cache

IGNORE_MARKS = 0x0008


def u16(*values):
    return struct.pack(">%dH" % len(values), *values)


def coverage_bytes(glyphs):
    return _coverage_bytes(frozenset(glyphs))


@lru_cache(maxsize=None)
def _coverage_bytes(glyphs):
    glyphs = sorted(glyphs)
    ranges = []
    for g in glyphs:
        if ranges and ranges[-1][1] == g - 1:
            ranges[-1][1] = g
        else:
            ranges.append([g, g])
    if 6 * len(ranges) < 2 * len(glyphs):
        out, index = u16(2, len(ranges)), 0
        for a, b in ranges:
            out += u16(a, b, index)
            index += b - a + 1
        return out
    return u16(1, len(glyphs), *glyphs)


class Rule:
    """One chained-context rule, written in reading order.

    before / after: glyph sets around the input; at: the input glyph sets;
    do: lookup applied to the first input glyph, or None to match and do
    nothing (which stops later rules from matching).
    """

    def __init__(self, before, at, after, do):
        self.before = [frozenset(x) for x in before]
        self.at = [frozenset(x) for x in at]
        self.after = [frozenset(x) for x in after]
        self.do = do


class Lookup:
    def __init__(self, kind, flag, subtables, inputs):
        self.kind, self.flag, self.subtables = kind, flag, subtables
        self.inputs = frozenset(inputs)


class Gsub:
    def __init__(self):
        self.helpers = []  # only reachable from rules
        self.steps = []  # applied to the whole buffer, in order

    # -- lookup constructors (return a Lookup, not yet scheduled) -----------
    def single(self, mapping):
        items = sorted(mapping.items())
        deltas = {(b - a) & 0xFFFF for a, b in items}
        if len(deltas) == 1:
            head = u16(1, 6, deltas.pop())
        else:
            head = u16(2, 6 + 2 * len(items), len(items), *[b for _, b in items])
        return Lookup(1, 0, [head + coverage_bytes(mapping)], mapping)

    def multiple(self, mapping):
        items = sorted(mapping.items())
        offset = 6 + 2 * len(items)
        offsets, body = [], b""
        for _, seq in items:
            offsets.append(offset + len(body))
            body += u16(len(seq), *seq)
        cov = offset + len(body)
        data = u16(1, cov, len(items), *offsets) + body + coverage_bytes(mapping)
        return Lookup(2, 0, [data], mapping)

    def ligature(self, mapping):
        sets = {}
        for seq, out in mapping.items():
            sets.setdefault(seq[0], []).append((seq, out))
        firsts = sorted(sets)
        offset = 6 + 2 * len(firsts)
        offsets, body = [], b""
        for first in firsts:
            ligs = sorted(sets[first], key=lambda x: (-len(x[0]), x[0]))
            offsets.append(offset + len(body))
            inner, inner_offsets = b"", []
            for seq, out in ligs:
                inner_offsets.append(2 + 2 * len(ligs) + len(inner))
                inner += u16(out, len(seq), *seq[1:])
            body += u16(len(ligs), *inner_offsets) + inner
        cov = offset + len(body)
        data = u16(1, cov, len(firsts), *offsets) + body + coverage_bytes(firsts)
        return Lookup(4, 0, [data], firsts)

    def context(self, rules, flag=0):
        inputs = frozenset().union(*[r.at[0] for r in rules])
        return Lookup(6, flag, list(rules), inputs)

    # -- scheduling ----------------------------------------------------------
    def step(self, lookup):
        self.steps.append(lookup)
        return len(self.steps) - 1

    def dispatch(self, lookup):
        """A one-rule lookup that calls `lookup` wherever it could apply.

        `lookup` is stored once however many times it is dispatched.
        """
        return Lookup(6, 0, [Rule([], [lookup.inputs], [], lookup)], lookup.inputs)

    # -- output ----------------------------------------------------------------
    def compile(self, features):
        """features: list of (tag, [step index, ...]), sorted by tag."""
        order, ids = list(self.steps), {}

        def visit(lookup):
            for rule in lookup.subtables:
                if isinstance(rule, Rule) and rule.do and id(rule.do) not in ids:
                    ids[id(rule.do)] = len(order)
                    order.append(rule.do)
                    visit(rule.do)

        for lookup in {id(x): x for x in self.steps}.values():
            visit(lookup)

        unique = list({id(x): x for x in order}.values())

        # Real subtables live after the lookup list, in chunks small enough
        # for 16-bit offsets, each followed by its own coverage pool.
        chunks, where = [], {}
        cur, pool, size = [], {}, 0

        def flush():
            nonlocal cur, pool, size
            if cur:
                chunks.append((cur, pool))
            cur, pool, size = [], {}, 0

        for lookup in unique:
            for i, sub in enumerate(lookup.subtables):
                if isinstance(sub, Rule):
                    covs = [coverage_bytes(c) for c in sub.before + sub.at + sub.after]
                    n = 10 + 2 * len(covs) + (4 if sub.do else 0)
                    n += sum(len(c) for c in set(covs) if c not in pool)
                else:
                    n = len(sub)
                if size + n > 60000:
                    flush()
                    if isinstance(sub, Rule):
                        n = 10 + 2 * len(covs) + 4 + sum(map(len, set(covs)))
                if isinstance(sub, Rule):
                    for c in covs:
                        pool.setdefault(c, None)
                cur.append((id(lookup), i, sub))
                size += n
        flush()

        blob = b""
        for subs, pool in chunks:
            sizes = [
                10 + 2 * len(s.before + s.at + s.after) + (4 if s.do else 0)
                if isinstance(s, Rule) else len(s)
                for _, _, s in subs
            ]
            pos, base = {}, sum(sizes)
            for c in pool:
                pos[c] = base
                base += len(c)
            start = 0
            data = b""
            for (lid, i, s), n in zip(subs, sizes):
                where[(lid, i)] = len(blob) + start
                if isinstance(s, Rule):
                    def offs(sets):
                        return [pos[coverage_bytes(c)] - start for c in sets]
                    d = u16(3, len(s.before), *offs(reversed(s.before)))
                    d += u16(len(s.at), *offs(s.at))
                    d += u16(len(s.after), *offs(s.after))
                    d += u16(1, 0, ids[id(s.do)]) if s.do else u16(0)
                else:
                    d = s
                assert len(d) == n
                data += d
                start += n
            blob += data + b"".join(pool)

        # Lookup tables: every subtable goes through a 32-bit Extension record.
        list_size = 2 + 2 * len(order)
        tables, table_at, ext_fixups = bytearray(), {}, []
        for lookup in unique:
            table_at[id(lookup)] = list_size + len(tables)
            n = len(lookup.subtables)
            head = 6 + 2 * n
            t = u16(7, lookup.flag, n, *[head + 8 * i for i in range(n)])
            for i in range(n):
                ext_fixups.append((len(tables) + head + 8 * i, lookup, i))
                t += u16(1, lookup.kind) + b"\0\0\0\0"
            tables += t
        lookups_len = list_size + len(tables)
        for at, lookup, i in ext_fixups:
            target = lookups_len + where[(id(lookup), i)] - (list_size + at)
            struct.pack_into(">L", tables, at + 4, target)
        assert max(table_at.values()) < 65536, "lookup list too large"
        lookup_list = u16(len(order), *[table_at[id(x)] for x in order]) + tables + blob

        n = len(features)
        langsys = u16(0, 0xFFFF, n, *range(n))
        script = u16(4, 0) + langsys
        scripts = u16(2) + b"DFLT" + u16(14) + b"latn" + u16(14) + script
        at, recs, bodies = 2 + 6 * n, b"", b""
        for tag, idx in features:
            recs += tag.encode() + u16(at + len(bodies))
            bodies += u16(0, len(idx), *idx)
        feature_list = u16(n) + recs + bodies
        header = 10
        a, b = header, header + len(scripts)
        c = b + len(feature_list)
        assert c < 65536, "too many scheduled lookups"
        self.stats = {
            "scheduled lookups": len(self.steps),
            "stored lookups": len(unique),
            "stored rules": sum(len(x.subtables) for x in unique),
            "visited subtables": sum(len(x.subtables) for x in order),
        }
        assert self.stats["visited subtables"] < 0x4000, "HarfBuzz would reject this"
        return u16(1, 0, a, b, c) + scripts + feature_list + lookup_list
