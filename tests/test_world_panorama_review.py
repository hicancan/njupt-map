import copy
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import pytest

from src.world.review.camera import basis, crop, FACE_BASIS, face_ray, recipe, rotation, sha, world_angles
from src.world.review.capture import check_clean_game, check_pins, pin_points, COLORS, probe_pack
from src.world.review.gate import compare, evaluate, load_frame, REQUIRED

ROOT=Path(__file__).resolve().parents[1]


def binding():
    return {'status':'verified_pose','xy_m':[17,-24],'z_m':-12,'heading_deg':91,'cube_level_status':'verified_level'}


@pytest.mark.parametrize('face,angles',[('f',(0,0)),('r',(90,0)),('b',(180,0)),('l',(-90,0)),('u',(0,-90)),('d',(0,90))])
def test_pixel_center_of_all_cube_faces(face,angles):
    assert np.allclose(face_ray(face,100,100,200),angles,atol=1e-8)
    if face not in ('u','d'):
        assert math.remainder(face_ray(face,150,100,200)[0]-angles[0],360)>0 # never mirrored
        assert face_ray(face,100,150,200)[1]>0


def test_adjacent_faces_and_poles():
    for face,a,neighbor,b in [('f',(200,100),'r',(0,100)),('f',(100,0),'u',(100,200)),
                              ('f',(100,200),'d',(100,0)),('r',(200,100),'b',(0,100)),
                              ('b',(200,100),'l',(0,100)),('l',(200,100),'f',(0,100))]:
        assert np.allclose(basis(*face_ray(face,*a,200))[:,2],basis(*face_ray(neighbor,*b,200))[:,2],atol=1e-8)


def test_crop_from_direction_field_across_three_faces(tmp_path):
    size=96
    axis=2*(np.arange(size)+.5)/size-1
    u,v=np.meshgrid(axis,axis)
    for face,B in FACE_BASIS.items():
        vec=np.stack([u,v,np.ones_like(u)],axis=-1)@B.T
        vec/=np.linalg.norm(vec,axis=2,keepdims=True)
        rgb=((vec+1)*127.5).round().astype('uint8')
        Image.fromarray(rgb).save(tmp_path/(face+'.jpg'),quality=100,subsampling=0)
    R=basis(32,4)@np.array([[math.cos(.12),-math.sin(.12),0],[math.sin(.12),math.cos(.12),0],[0,0,1]])
    for h,p in [(37,18),(-132,60),(0,0),(156,-75)]:
        im=np.asarray(crop(tmp_path,(73,51),h,p,66,R))
        mid=im[25,36]
        center=basis(h,p)[:,2]; ref=(center+1)*127.5
        assert np.max(np.abs(mid-ref))<4
        # Off-center sample must match the *world-leveled* frame, not the rolled camera.
        az,el=world_angles(R,h,p)
        dp=np.array([(55.5-73/2)*2/51*math.tan(math.radians(33)),0,1])
        ideal=(R.T@basis(az,el)@dp)/np.linalg.norm(dp)
        assert np.max(np.abs(im[25,55]-(ideal+1)*127.5))<4


def test_pose_gate_world_eye_and_aspect():
    b=binding()
    with pytest.raises(ValueError):recipe('x',{**b,'status':'position_consistent'},0,0)
    with pytest.raises(ValueError):recipe('x',{**b,'cube_level_status':'unknown'},0,0)
    with pytest.raises(ValueError):rotation(np.diag([1,-1,1]))
    c=recipe('x',b,2,8,width=800,height=800,vfov=60)
    assert c['eye_xyz']==[16.5,-11.5,-24.5]
    assert math.isclose(math.degrees(c['yaw_luanti_rad']),-93)
    assert math.isclose(c['fov_setting']*math.sqrt(1.6),60)


def test_fiducials_fail_even_if_game_is_a_real_image():
    cfg=recipe('test',binding(),2,1)
    im=Image.new('RGB',(cfg['width'],cfg['height']),'grey')
    with pytest.raises(ValueError,match='missing'):check_pins(im,cfg)
    d=ImageDraw.Draw(im)
    for rgb,(x,y) in zip(COLORS,pin_points(cfg)[1]):
        x,y=round(x-.5),round(y-.5)
        d.rectangle((x-4,y-4,x+4,y+4),fill=rgb)
    assert max(m['residual_px'] for m in check_pins(im,cfg))<1
    assert probe_pack(cfg)==probe_pack(cfg)


def test_server_ack_and_matching_hash_cannot_hide_stale_calibration_frame(tmp_path):
    cfg = recipe('test', binding(), 2, 1, width=480, height=270)
    clean = Image.new('RGB', (cfg['width'], cfg['height']), 'grey')
    cal = clean.copy()
    targets = pin_points(cfg)[1]

    def draw_pin(draw, index):
        x,y = (round(p-.5) for p in targets[index])
        draw.rectangle((x-4, y-4, x+4, y+4), fill=COLORS[index])

    for i in range(3):
        draw_pin(ImageDraw.Draw(cal), i)
    game = clean.copy()
    # Even one retained waypoint makes the frame ineligible.
    draw_pin(ImageDraw.Draw(game), 1)
    check_clean_game(clean, cfg)
    with pytest.raises(ValueError, match='calibration marker remains'):
        check_clean_game(game, cfg)
    cal.save(tmp_path/'calibration.png')
    clean.save(tmp_path/'reference.png')
    game.save(tmp_path/'game.png')
    data = {'format': 'world-panorama-frame-v1', 'camera': cfg,
            'pins': check_pins(cal, cfg), 'faces_sha256': {f: f for f in 'frblud'}}
    capture = tmp_path/'capture.json'
    for frame in ('game', 'reference', 'calibration'):
        data[frame+'_sha256'] = sha(tmp_path/f'{frame}.png')
    capture.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='calibration marker remains'):
        load_frame(tmp_path)
    clean.save(tmp_path/'game.png')
    data['game_sha256'] = sha(tmp_path/'game.png')
    capture.write_text(json.dumps(data))
    assert load_frame(tmp_path) == data


def test_photo_similarity_or_unlocated_place_cannot_pass(tmp_path):
    views=json.loads((ROOT/'bindings/panoramas/views.json').read_text())['views']
    assert tuple(views)==REQUIRED
    assert all(v['features'] for v in views.values())
    r=evaluate(views,{},tmp_path,tmp_path)
    assert r['status']=='blocked'
    assert {r['scenes'][k]['status'] for k in REQUIRED}=={'unlocated'}
    b={k:binding() for k in REQUIRED}
    assert {v['status'] for v in evaluate(views,b,tmp_path,tmp_path)['scenes'].values()}=={'reference_missing'}


def test_missing_landmark_or_changed_camera_cannot_be_masked_by_other_improvement():
    f={'camera':{'width':960,'height':540},'faces_sha256':{},'engine_wasm_sha256':'w','launcher_sha256':'l',
       'browser_version':'b','camera_overlay_sha256':'o','reference_sha256':'s','game_sha256':'game'}
    row={'reviewer':'independent reviewer','verdict':'recognizable','game_sha256':'game',
         'reference_sha256':'s','relative':'unchanged','features':{
             'gate':{'reference_px':[50,45],'game_px':[55,45]},'stairs':{'reference_px':[80,80],'game_px':[82,82]}}}
    intent={'features':['gate','stairs'],'repeatability_px':1}
    assert compare(intent,f,f,row,row)['relative']=='unchanged'
    cur=copy.deepcopy(row);cur['features']['stairs']['game_px']=[100,100]
    cur['features']['gate']['game_px']=[50,45]
    with pytest.raises(ValueError,match='regress'): compare(intent,f,f,row,cur)
    del cur['features']['stairs']
    with pytest.raises(ValueError,match='feature set'): compare(intent,f,f,row,cur)
    with pytest.raises(ValueError,match='re-baseline'):compare(intent,f,{**f,'browser_version':'other'},row,row)

def test_supported_measured_pose_is_not_a_surveyed_point():
    from src.world.review.camera import supported
    b={'status':'supported_pose','xy_m':[59.64092,-883.24933],'z_m':-15.57983,
       'heading_deg':.15165,'cube_rdf_to_enu':[[.99998,.00597,.00265],[-.00268,.00635,.99998],[.00595,-.99996,.00637]],
       'holdout_independence':'whole_objects','holdout_angle_deg':{'n':5,'rms':1.87322,'max':3.79212}}
    assert supported(b)
    assert not supported({**b,'holdout_independence':'same_plane'})
    assert not supported({**b,'holdout_angle_deg':{'n':5,'rms':10,'max':18}})
    cfg=recipe('street',b,122,5)
    assert math.isclose(-math.degrees(cfg['yaw_luanti_rad']),122.11,abs_tol=.2)
    assert cfg['pitch_luanti_rad']!=math.radians(5)


def test_same_size_media_or_stale_pose_input_refused(tmp_path):
    from src.world.review.capture import validate_controls,validate_faces
    from src.world.review.camera import sha
    scene='sample'; directory=tmp_path/scene;directory.mkdir()
    (tmp_path/'scenes.json').write_text(json.dumps({'scenes':[{'view':'gro','scene':scene,'face':24}]}))
    faces={}
    for k,f in enumerate('frblud'):
        p=directory/(f+'.jpg');Image.new('RGB',(24,24),(30*k,0,0)).save(p);faces[f]=sha(p)
    controls=tmp_path/'controls.json'
    doc={'scene':scene,'face_sha256':{'f':faces['f']},'controls':[{'face':'f'}]}
    controls.write_text(json.dumps(doc))
    binding={'input_sha256':sha(controls)}
    validate_faces(tmp_path,scene,faces);validate_controls(controls,scene,binding,faces)
    (directory/'b.jpg').write_bytes((directory/'d.jpg').read_bytes()) # unmeasured face, same exact dimensions
    with pytest.raises(ValueError,match='digest changed'):validate_faces(tmp_path,scene,faces)
    fake={**faces,'f':faces['l']}
    with pytest.raises(ValueError,match='ground measurement'):validate_controls(controls,scene,binding,fake)
    controls.write_text(json.dumps({**doc,'controls':[{'face':'r'}]}))
    with pytest.raises(ValueError,match='measurement file digest'):validate_controls(controls,scene,binding,faces)
    with pytest.raises(ValueError,match='lacks a source digest'):
        validate_controls(controls,scene,{'input_sha256':sha(controls)},faces)


def test_cannot_mix_hashes_even_with_six_individually_accepted_pictures():
    from src.world.review.gate import pack_consistency
    a='a'*64;b='b'*64
    references={k:a for k in REQUIRED}
    assert pack_consistency(references,a) is None
    assert pack_consistency(references,b) is not None
    assert pack_consistency({**references,REQUIRED[-1]:b},a) is not None
    assert pack_consistency({**references,REQUIRED[-1]:''}) is not None
