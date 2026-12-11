"""Walkable voxel contracts; no assumptions about a specific campus building."""


import numpy as np
from shapely.geometry import Point

from src.world.columns import connected_base
from src.world.grid import Grid
from src.world.interiors import (
    COMMON, DOOR_X, DOOR_Z, ROOM, STAIR, VOID, WALL, choose_run, room_layout,
)


def geometry(explicit=None):
    grid=Grid(10,-20,12,9)
    plate=np.ones(grid.shape,bool)
    plate[:,0]=False
    room=np.zeros(grid.shape,bool)
    room[2:7,2:7]=True
    core=np.zeros_like(room)
    core[1:8,8:11]=True
    return room_layout(plate,[('room',room)],[('stairs',core)],explicit or {},grid)


def test_unobserved_threshold_has_two_horizontal_walkable_witnesses():
    a,doors,miss=geometry()
    assert len(doors)==1 and not miss and not a[:,0].any()
    d=doors[0]; j,i=d['z']+20,d['x']-10
    assert d['source']=='inferred'
    assert a[j,i] in (DOOR_X,DOOR_Z)
    assert a[j-d['dz'],i-d['dx']]==ROOM
    assert a[j+d['dz'],i+d['dx']] in (COMMON,STAIR)
    # All other edges of the room remain partitions.
    assert np.count_nonzero(a==WALL)==15


def test_explicit_threshold_is_scoped_to_its_own_room_and_tolerance():
    origin=Point(16.5,-15.5)
    opened={'width_m':1,'height_m':2}
    deck,ds,_=geometry({'room':[(origin,opened,'door/0')]})
    assert [(d['x'],d['z'],d['source'],d['id']) for d in ds]==[(16,-16,'authored','door/0')]
    for point,desc in [(origin,dict(opened,closed=True)),(origin,None),
                       (origin,dict(opened,width_m=.6)),(Point(120,120),opened)]:
        deck,ds,omitted=geometry({'room':[(point,desc,'door/0')]})
        assert not ds and 'room' in omitted and not np.isin(deck,[DOOR_X,DOOR_Z]).any()


def test_no_inferred_connection_through_another_room_or_exterior():
    grid=Grid(0,0,3,3)
    room=np.ones(grid.shape,bool)
    deck,doors,miss=room_layout(room,[('a',room)],[],{},grid)
    assert not doors and miss and deck[1,1]==ROOM


def test_touching_roof_cap_joins_but_overhang_and_other_owner_do_not():
    masks=np.ones((1,3),bool)
    old=np.full((1,3),8)
    lower=(masks,0,4)
    middle=(np.array([[True,False,True]]),4,8)
    got=connected_base(old,np.array([[True,True,False]]),[lower,middle])
    assert got.tolist()==[[0,8,8]] and old.tolist()==[[8,8,8]]


def test_runs_require_overlapping_cores_and_two_full_landings():
    avail=np.ones((3,9),bool)
    j,k,dz,dx=choose_run(avail,avail,avail,4)
    for i in range(-1,5):
        assert 0<=j+i*dz<3 and 0<=k+i*dx<9 and avail[j+i*dz,k+i*dx]
    tiny=np.ones((3,3),bool)
    assert choose_run(tiny,tiny,tiny,4) is None
    broken=avail.copy();broken[:,4]=False
    assert choose_run(broken,avail,avail,4) is None
