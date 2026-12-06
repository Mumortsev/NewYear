#!/usr/bin/env python3
"""Build a listening preview from licensed REAL recordings in sfx/original.
No procedural synthesis or generated noises. Requires ffmpeg/ffprobe.
"""
from pathlib import Path
import subprocess, json, shutil
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'sfx'/'original'
OUT=ROOT/'preview'
PARTS=OUT/'parts'
PARTS.mkdir(parents=True,exist_ok=True)
clips=[
('S00_radio_static.mp3','Радиопомехи и настройка волны',4.2),
('S01_bells_tiny.mp3','Маленькие бубенцы',3.3),
('S02_bell_single.mp3','Один звон колокольчика',1.1),
('S03_fanfare.mp3','Короткие фанфары',4.4),
('S04_footsteps_floor.mp3','Шаги гостя по полу',4.5),
('S05_box_flaps.mp3','Открывают коробку',0.8),
('S06_handbell.mp3','Ручной колокольчик',3.6),
('S07_wrapping_paper.mp3','Шуршание подарочной бумаги',5.0),
('S08_footsteps_snow.mp3','Реальные шаги по снегу',5.0),
('S09_bells_shaken.mp3','Колокольчик трясут',3.7),
('S10_magic_sparkle.mp3','Волшебный эффект',4.2),
('S11_laughter_children.mp3','Детский смех',5.5),
('S12_cheering_crowd.mp3','Радостные возгласы зрителей',5.0),
('S13_unwrapping_present.mp3','Распаковка подарка',5.0),
('S14_magic_wand.mp3','Волшебные искры',3.3),
('S15_twinkling.mp3','Короткий сказочный акцент',0.6),
('S16_door_bell.mp3','Дверной колокольчик',4.5),
('S17_laugh_santa.mp3','Смех Деда Мороза (вариант)',2.5),
('S18_children_clap.mp3','Аплодисменты детей',5.5),
]
def run(*a): subprocess.run(a,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
def duration(p):
    data=subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(p)])
    return float(json.loads(data)['format']['duration'])
def timefmt(sec):
    m,s=divmod(round(sec,1),60)
    return f'{int(m):02d}:{s:04.1f}'
manifest=['# Реальные записи для «Сказочного огонька»','','Прослушивание выполнено по исходным записанным аудиофайлам, а не сгенерированным звукам.','По одному эффекту за раз, с паузой 1,1 секунды.','', '| Время | Звук | Исходный файл |', '|---|---|---|']
concat=[]
seconds=0.0
silence=PARTS/'silence.wav'
run('ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','1.1','-c:a','pcm_s16le',str(silence))
for i,(name,label,requested) in enumerate(clips,1):
    original=SRC/name
    if not original.exists(): raise FileNotFoundError(original)
    length=min(requested,max(0.1,duration(original)-0.07))
    part=PARTS/f'{i:02d}.wav'
    fade=max(0.01,length-0.17)
    run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(original),'-t',str(length),
        '-af',f'aresample=48000,loudnorm=I=-19:TP=-2:LRA=12,afade=t=in:st=0:d=0.04,afade=t=out:st={fade:.2f}:d=0.16',
        '-ac','2','-ar','48000','-c:a','pcm_s16le',str(part))
    real=duration(part)
    manifest.append(f'| {timefmt(seconds)} | {label} | {name} |')
    concat.append(part)
    seconds+=real
    if i!=len(clips):
        concat.append(silence);seconds+=duration(silence)
playlist=PARTS/'concat.txt'
playlist.write_text(''.join(f"file '{p.name}'\n" for p in concat),encoding='utf-8')
target=OUT/'Skazochny_Ogonyok_REAL_SFX_Preview.mp3'
run('ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(playlist),'-codec:a','libmp3lame','-q:a','2','-metadata','title=Skazochny Ogonyok - Real sound effects preview','-metadata','comment=Original field recordings, license details in SFX_SOURCES.md',str(target))
manifest+=['','Это черновой подбор для прослушивания. Утвердите звуки до платной озвучки.','Оригиналы и лицензии: ../SFX_SOURCES.md']
(OUT/'TIMECODES.md').write_text('\n'.join(manifest)+'\n',encoding='utf-8')
print('CREATED',target,'seconds:',round(duration(target),1),'bytes:',target.stat().st_size)
