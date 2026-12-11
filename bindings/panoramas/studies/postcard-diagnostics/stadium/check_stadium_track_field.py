"""Replay the no-pass safeguards without private imagery. Run beside stadium-track-field.json:
python check_stadium_track_field.py [stadium-track-field.json] """
from pathlib import Path
import json,sys,math
import numpy as np
from scipy.spatial.transform import Rotation
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('stadium-track-field.json')
d=json.loads(p.read_bytes())
T=d['racing_line_measurements'];U=d['independent_vertical_and_pitch_checks'];F=d['historical_201_annotation_recapture'];A=d['three_panorama_readability']
assert d['consumer_pose'] is None and d['status']=='diagnostics_only' and d['walkthrough_or_appearance_acceptance'] is False
assert len(T['lane_observations_fxy_k_from_outer'])==67
assert T['fit']['rank']==6 and max(i['track_held_face_px']['rms'] for i in T['leave_one_face'])>16
def test_rays(tilt,computed):
 up=(np.array([[1,0,0],[0,0,1],[0,-1,0]])@Rotation.from_euler('xz',tilt,degrees=True).as_matrix())[2,:]
 for o,val in zip(U['objects'],computed):
  def ray(x,y):
   a=(x+.5)/400-1;b=(y+.5)/400-1
   return {'f':[a,b,1.],'r':[1.,b,-a],'b':[-a,b,-1.],'l':[-1.,b,a]}[o['face']]
  normal=np.cross(*[ray(*xy) for xy in o['pixels']]);normal/=np.linalg.norm(normal)
  np.testing.assert_allclose(np.degrees(np.arcsin(normal@up)),val,atol=1e-7)
test_rays(U['fit_from_old_gym_corner_and_fence_deg'],U['all_signed_vertical_plane_errors_deg'])
test_rays(T['fit']['v_ENh_yaw_P_R'][4:],U['track_only_signed_vertical_plane_errors_deg'])
for row in U['constrained_track_fit']['no_plane_in_fit_four_foot_checks']:
 assert abs(math.dist(row['observed_uv'],row['predicted_uv'])-row['norm_error_px'])<1e-6
assert U['constrained_track_fit']['no_plane_in_fit_four_foot_checks'][0]['norm_error_px']>160
assert len(F['held7'])==7
assert not F['original_frame_available_in_cloud'] and F['source_video_pixels_redistributed']==False
assert all(abs(math.dist(r['rectified_xy_m'],r['nominal_xy_m'])-r['nominal_to_mark_m'])<1e-6 for r in F['held7'])
assert len(A['views'])==3 and A['verified_lane_radius_m'] is None and A['verified_tangent_field_controls']==0
print('OK: 67 track paint samples, 4 independent plumbs, 7 historic marking annotations, 3 source panorama views; dated field position remains diagnostic.')
