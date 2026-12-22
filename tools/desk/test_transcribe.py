"""Verify offline ASR contracts without opening the user's library or audio."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import transcribe as asr
import sentences


def row(start,end,text):
    return dict(offsets={'from':start,'to':end},text=text)


class TranscribeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.item={'id':'sample','file':str(root/'英文 播客.mp3')}
        Path(self.item['file']).write_bytes(b'audio placeholder')
        for module,name,path in [(asr,'RUNTIME',root), (asr,'CACHE',root/'cache'), (asr.lib,'FF',root/'ffmpeg.exe')]:
            change=patch.object(module,name,path)
            change.start()
            self.addCleanup(change.stop)
        for path in [asr.lib.FF,root/'whisper-cli.exe',root/asr.MODEL]:
            path.touch()
        self.calls=[]
        self.segments=[row(0,1500,' Hello, world.'),row(1450,8000,' How are you?')]
        def offline(command,timeout):
            self.calls.append(command)
            if command[0]==str(asr.lib.FF):
                with wave.open(command[-1],'wb') as stream:
                    stream.setparams((1,2,16000,0,'NONE','uncompressed'))
                    stream.writeframes(b'\0\0'*(16000*4))
            else:
                output=(root/command[command.index('-of')+1]).with_suffix('.json')
                output.write_text(json.dumps(dict(transcription=self.segments)),encoding='utf8')
        helper=patch.object(asr,'_run',side_effect=offline)
        helper.start()
        self.addCleanup(helper.stop)

    def test_default_excerpt_cached_and_full_separate(self):
        first=asr.generate(self.item)
        self.assertEqual(asr.generate(self.item),first)
        self.assertEqual(len(self.calls),2)
        ff,cli=self.calls
        self.assertEqual(ff[ff.index('-t')+1],'300')
        self.assertEqual(ff[ff.index('-protocol_whitelist')+1],'file')
        self.assertIn(asr.MODEL,cli)
        self.assertIn('-ng',cli)
        self.assertIn('00:00:01,500 --> 00:00:04,000',first.read_text(encoding='utf8'))
        full=asr.generate(self.item,minutes=0)
        self.assertNotEqual(first,full)
        self.assertNotIn('-t',self.calls[2])
        self.assertCountEqual(list(asr.CACHE.iterdir()),[first,full])
        Path(self.item['file']).write_bytes(b'new recording')
        self.assertNotEqual(asr.generate(self.item),first)

    def test_concurrent_requests_reuse_the_same_srt(self):
        with ThreadPoolExecutor(max_workers=3) as workers:
            outputs=list(workers.map(asr.generate,[self.item]*3))
        self.assertEqual(len(set(outputs)),1)
        self.assertEqual(len(self.calls),2)

    def test_bad_media_minutes_and_silence(self):
        for n in (-1,True,'5',0.25):
            with self.assertRaises(ValueError):
                asr.generate(self.item,n)
        with self.assertRaises(ValueError):
            asr.generate(dict(id='a',file=''))
        self.assertFalse(self.calls)
        self.segments=[row(0,1000,'[BLANK_AUDIO]'),row(0,1000,'(music)'),row(8000,9000,'Too late')]
        with self.assertRaisesRegex(ValueError,'未识别'):
            asr.generate(self.item)
        self.assertEqual(list(asr.CACHE.iterdir()),[])

    def test_long_timestamp_and_corrupt_offsets(self):
        text=asr._srt([row(None,120,'invalid'),row(123,123,'zero'),
                       row(3600012,3603599,'Long recording')],3660000)
        self.assertEqual(text,'1\n01:00:00,012 --> 01:00:03,599\nLong recording\n')

    def test_failure_removes_temporary_audio(self):
        with patch.object(asr,'_run',side_effect=ValueError('failed')):
            with self.assertRaisesRegex(ValueError,'failed'):
                asr.generate(self.item)
        self.assertFalse(list(asr.CACHE.iterdir()))

    def test_preview_skips_second_model_without_affecting_full_subtitles(self):
        cues=[[1.5,4.5,'The first sentence. Here is'],[4.5,7.0,'the second one.']]
        with patch.object(sentences,'CACHE',asr.CACHE),patch('sentence_audio.align',return_value=True) as align:
            preview=dict(self.item,auto_sub=True,excerpt_minutes=5)
            rows=sentences.build(preview,cues)
            self.assertEqual([r[2] for r in rows],['The first sentence.','Here is the second one.'])
            self.assertEqual((rows[0][0],rows[-1][1]),(1.5,7.0))
            align.assert_not_called()
            aligned=sentences.build(self.item,cues)
            align.assert_called_once()
            self.assertEqual(sentences.build(preview,cues),aligned)
            self.assertEqual(align.call_count,1)


if __name__=='__main__':
    unittest.main()
