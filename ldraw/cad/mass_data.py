"""Provisional mass properties for the components present in a packaging layout."""


from ldraw.cad.connections import clean

# Same prior assumptions used by the frozen bench prototype mass screen.
PRIOR_MASSES_G = {
    "t1190c01.dat": (92, 75, 105), "t1116c01.dat": (90, 75, 110),
    "22169.dat": (56, 45, 68), "44771.dat": (29, 22, 38),
    "41897.dat": (15, 10, 23), "15038.dat": (21, 17, 28), "56908.dat": (13, 9, 18),
}
