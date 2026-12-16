#!/usr/bin/env python3
"""Append an existing minute-segmented transcript to source.md, offline."""
import argparse
from pathlib import Path
import re


def append_transcript(source,transcript,number,video_id,topic):
    heading=f'## 讲者口述 · 影片 {number}（{video_id}，{topic}）'
    if heading in source:raise ValueError('该影片标题已经存在；请人工核对，不能重复追加')
    paragraphs=[];previous=-1
    for lineno,line in enumerate(transcript.splitlines(),1):
        if not line.strip():continue
        match=re.fullmatch(r'\[(\d{1,3}):([0-5]\d)\]\s+(.+)',line.strip())
        if not match:raise ValueError(f'字幕 L{lineno} 不是 [mm:ss] 正文')
        minute=int(match[1]);second=int(match[2])
        if minute<=previous:raise ValueError(f'字幕 L{lineno} 不是按分钟递增的一段；先整理为每分钟一行')
        previous=minute
        paragraphs.append(f'[{minute:02d}:{second:02d}] {match[3]}')
    if not paragraphs:raise ValueError('字幕为空')
    return source.rstrip()+'\n\n'+heading+f'\n\n来源 URL: https://youtu.be/{video_id}\n\n'+'\n\n'.join(paragraphs)+'\n',len(paragraphs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True);p.add_argument('--transcript',required=True)
    p.add_argument('--number',type=int,required=True);p.add_argument('--video-id',required=True);p.add_argument('--topic',required=True)
    a=p.parse_args()
    try:
        path=Path(a.source)
        result,count=append_transcript(path.read_text(),Path(a.transcript).read_text(),a.number,a.video_id,a.topic)
        path.write_text(result)
        print(f'追加影片 {a.number} {a.video_id}：{count} 分钟块；请重新登记 coverage 和语义评审')
        return 0
    except (ValueError,OSError) as e:print('ERROR TRANSCRIPT:',e);return 1


if __name__=='__main__':raise SystemExit(main())
