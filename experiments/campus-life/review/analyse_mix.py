"""Match source snippets against the recorded final game bus; never generate the listening excerpt from an asset."""
from pathlib import Path
import argparse,subprocess,json
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt
def pcm(path,pitch=1):
    args=['ffmpeg','-v','error','-i',str(path)]
    if pitch!=1:args+=['-af',f'asetrate={22050*pitch},aresample=8000']
    return np.frombuffer(subprocess.check_output(args+['-f','f32le','-ac','1','-ar','8000','-']),dtype='<f4').astype('f8')
def compare(record,ref):
    ref=ref-ref.mean()
    ref_energy=np.dot(ref,ref);n=len(ref)
    scores=fftconvolve(record,ref[::-1],mode='valid')
    c=np.concatenate(([0],np.cumsum(record**2)))
    denom=np.sqrt(np.maximum(c[n:]-c[:-n],1e-12)*ref_energy)
    corr=scores/denom;at=int(np.argmax(corr));return {'ncc':round(float(corr[at]),6),'time_s':round(at/8000,4)}
def report(record,sounds):
    wave=pcm(record);result={'captured_s':len(wave)/8000,'rms_dbfs':round(float(20*np.log10(np.sqrt(np.mean(wave**2)))),2),'peak_dbfs':round(float(20*np.log10(np.max(np.abs(wave)))),2)}
    breeze=pcm(sounds/'campus_life_breeze.ogg');result['wind_windows']=[dict(source_s=i,**compare(wave,breeze[i*8000:(i+1)*8000])) for i in (2,5,9,14,19,21)]
    result['bird_windows']={}
    band=butter(4,[1600,3600],fs=8000,btype='bandpass',output='sos');filtered=sosfilt(band,wave)
    for kind in 'ab':
        atom=pcm(sounds/('campus_life_bird_'+kind+'.ogg'),.99)
        result['bird_windows'][kind]={'broadband':compare(wave,atom),'1600_3600_Hz':compare(filtered,sosfilt(band,atom))}
    return result
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('actual_game_output',type=Path);ap.add_argument('sound_assets',type=Path);args=ap.parse_args()
    print(json.dumps(report(args.actual_game_output,args.sound_assets),indent=2))
