"""Redundant-via pass (sky130A, magic layer names, coordinates in nm).

For every contact area that magic would turn into a single cut, try to stretch it by one
cut pitch (left/right/down/up) so magic generates a second cut.  Pads on the lower and upper
layer are added around the new area.  A direction is accepted only if, on every touched layer,
the new geometry grown by that layer's minimum spacing touches nothing except the metal piece
that already belongs to this via (so no new short and no new spacing violation to other nets),
and the new contact area keeps contact-to-contact spacing to other contacts of its kind.
Magic DRC + LVS are run afterwards by the normal flow; `reject` lets that flow drop
individual additions again.

Rule numbers (sky130A.tech, cifoutput squares-grid border/size/sep, drc section):
  mcon : cut 170 sep 190 border 0  -> pitch 360; met1 surround 30 (60 directional)
  via1 : cut 150 sep 170 border 55 -> pitch 320; met1/met2 surround 30 directional
  via2 : cut 200 sep 200 border 40 -> pitch 400; met2 45 directional, met3 25
  via3 : cut 200 sep 200 border 60 -> pitch 400; met3 30 directional, met4 5
  spacing: li 170, met1 140, met2 140, met3 300, met4 300
  contact-area spacing: mcon 190, via1 60, via2 120, via3 80; via2-mimcap 100, via3-mimcap 80
"""
import os
import klayout.db as db
DBG = os.environ.get("VD_DEBUG")

LI = ("locali", "viali", "polycont", "ndiffc", "pdiffc", "nsubdiffcont", "psubdiffcont")
M1 = ("metal1", "viali", "via1")
M2 = ("metal2", "via1", "via2")
M3 = ("metal3", "via2", "via3", "mimcap")
M4 = ("metal4", "via3", "mimcapcontact")
PO = ("poly", "polycont", "nmos", "pmos", "nmoslvt", "pmoslvt", "xpolycontact", "xpolyres")
DIFF = ("ndiff", "pdiff", "nsubdiff", "psubdiff", "ndiffc", "pdiffc", "nsubdiffcont", "psubdiffcont")
SPACE = {"po": 210, "li": 170, "m1": 140, "m2": 140, "m3": 300, "m4": 300}
OBST = {"po": (DIFF, 75)}            # always foreign for that layer (poly pad must never reach diffusion)
GROUP = {"po": PO, "li": LI, "m1": M1, "m2": M2, "m3": M3, "m4": M4}
# contact: (pitch, two-cut length, [(layer group, pad grow nm)], contact-area spacing)
VIAS = {
    # licon on poly: cut 170 sep 170 -> pitch 340; poly surround 50 (80 dir), li 80 dir; pc-pc 170, pc-diff 190/235
    "polycont": (340, 510, [("po", 80), ("li", 0)], 170),
    "viali": (360, 530, [("li", 0), ("m1", 60)], 190),
    "via1": (320, 580, [("m1", 30), ("m2", 30)], 60),
    "via2": (400, 680, [("m2", 45), ("m3", 40)], 120),
    "via3": (400, 720, [("m3", 30), ("m4", 30)], 80),
}
PAD_LAYER = {"po": "poly", "li": "locali", "m1": "metal1", "m2": "metal2", "m3": "metal3", "m4": "metal4"}
MIM_SP = {"via2": 100, "via3": 80}
EXTRA_OBST = {"polycont": (("ndiffc", "pdiffc", "nsubdiffcont", "psubdiffcont", "ndiff", "pdiff", "nsubdiff",
                            "psubdiff", "nmos", "pmos", "nmoslvt", "pmoslvt", "xpolycontact"), 190)}


def _reg(shapes, names):
    r = db.Region()
    for n in names:
        for b in shapes.get(n, []):
            r.insert(db.Box(*b))
    return r.merged()


def double(shapes, reject=(), log=None, only=None, kinds=None, keepout=None, avoid=None):
    """shapes: dict magic layer -> list of (x1,y1,x2,y2) nm (modified in place).
    Returns dict contact -> [n_single, n_doubled]; added geometry per via is recorded in
    shapes['_added'] as (contact, centre, [(layer, box), ...])."""
    stats = {}
    added = shapes.setdefault("_added", [])
    cache = {}
    def L(g):
        if g not in cache: cache[g] = _reg(shapes, GROUP[g])
        return cache[g]
    for via, (pitch, need, pads, csp) in VIAS.items():
        if kinds and via not in kinds:
            continue
        areas = _reg(shapes, (via,))
        if areas.is_empty():
            continue
        n1 = n2 = 0
        mim = _reg(shapes, ("mimcap",)) if via in MIM_SP else db.Region()
        # a connection = one piece of (lower AND upper layer); it is already redundant if it holds
        # two or more contact areas (e.g. a stitched met3/met4 run with a via3 on every node)
        ov = (L(pads[0][0]) & L(pads[1][0])).merged()
        for poly in list(areas.each()):
            bb = poly.bbox()
            if bb.width() >= need or bb.height() >= need:
                continue                                      # already >= 2 cuts
            if areas.interacting(ov.interacting(db.Region(bb))).count() >= 2:
                continue
            if only is not None and only.interacting(db.Region(bb)).is_empty():
                continue
            n1 += 1
            c = bb.center()
            if (c.x, c.y) in reject:
                continue
            layers = {g: L(g) for g, _ in pads}
            own = {g: layers[g].interacting(db.Region(bb)) for g, _ in pads}
            others_c = areas - db.Region(poly)
            if via in EXTRA_OBST:
                others_c = others_c + _reg(shapes, EXTRA_OBST[via][0]).sized(EXTRA_OBST[via][1] - csp)
            ok = None
            for dx, dy in ((pitch, 0), (-pitch, 0), (0, pitch), (0, -pitch)):
                nb = bb + db.Box(bb).moved(dx, dy)            # union box of old + shifted area
                if nb.width() < need and nb.height() < need:
                    continue
                if not (others_c & db.Region(nb.enlarged(csp, csp))).is_empty():
                    if DBG == via: print(via, c, (dx, dy), "contact spacing")
                    continue
                if via in MIM_SP and not (mim & db.Region(nb.enlarged(MIM_SP[via], MIM_SP[via]))).is_empty():
                    continue
                geo, good = [], True
                for g, grow in pads:
                    pad = nb.enlarged(grow, grow)
                    if keepout is not None and not keepout.contains(pad.p1) or \
                            keepout is not None and not keepout.contains(pad.p2):
                        good = False          # stay clear of the cell outline (unknown neighbours)
                        break
                    if avoid is not None and not avoid.interacting(db.Region(pad)).is_empty():
                        good = False          # stay clear of pins (the parent lands via stacks there)
                        break
                    newpart = db.Region(pad) - layers[g]        # only geometry that is really new
                    halo = newpart.sized(SPACE[g])
                    foreign = (layers[g] - own[g]) & halo
                    if g in OBST:
                        foreign = foreign + (_reg(shapes, OBST[g][0]) & newpart.sized(OBST[g][1]))
                    if not foreign.is_empty():
                        if DBG == via: print(via, c, (dx, dy), "layer", g, foreign.bbox())
                        good = False
                        break
                    geo.append((PAD_LAYER[g], (pad.left, pad.bottom, pad.right, pad.top)))
                if good:
                    ok = [(via, (nb.left, nb.bottom, nb.right, nb.top))] + geo
                    break
            if ok:
                areas.insert(db.Box(*ok[0][1])); areas.merge()
                for layer, b in ok:
                    shapes.setdefault(layer, []).append(b)
                for g, _ in pads: cache.pop(g, None)
                added.append((via, (c.x, c.y), ok))
                n2 += 1
        stats[via] = [n1, n2]
    if log:
        log(" ".join(f"{k}: {v[1]}/{v[0]} doubled" for k, v in stats.items()))
    return stats


_RULE_MAP = [(("licon", "poly", "npc"), {"polycont"}),
             (("local interconnect", "li.", "li1"), {"polycont", "viali"}),
             (("mcon", "metal1", "met1"), {"viali", "via1"}),
             (("via1", "metal2", "met2", "via.", "via "), {"via1", "via2"}),
             (("via2", "metal3", "met3"), {"via2", "via3"}),
             (("via3", "metal4", "met4"), {"via3"})]


def blame(errors, added, margin=400):
    """errors: [(why, (x1,y1,x2,y2) nm)]; added: viadouble _added list.
    Returns centres of additions to drop: near an error AND of a contact type the rule is about."""
    bad = set()
    for why, (x1, y1, x2, y2) in errors:
        w = why.lower()
        kinds = set().union(*[k for keys, k in _RULE_MAP if any(t in w for t in keys)]) or set(VIAS)
        for via, c, geo in added:
            if via in kinds and any(b[0] - margin <= x2 and x1 <= b[2] + margin and
                                    b[1] - margin <= y2 and y1 <= b[3] + margin for _, b in geo):
                bad.add(c)
    if errors and not bad:                       # nothing matched by rule name: fall back to proximity
        for why, (x1, y1, x2, y2) in errors:
            for via, c, geo in added:
                if any(b[0] - margin <= x2 and x1 <= b[2] + margin and b[1] - margin <= y2 and y1 <= b[3] + margin
                       for _, b in geo):
                    bad.add(c)
    return bad
