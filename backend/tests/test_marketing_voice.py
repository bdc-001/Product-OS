import base64
import json
import math

import pytest

from app.services.marketing_voice import align_words, save_sse_take, load_timing


def timing(text, starts, ends):
    return {'words':text.split(),'start':starts,'end':ends}


def test_alignment_follows_irregular_speech_and_preserves_approved_punctuation():
    result=align_words('Read the prompt. Then test.',timing('Read the prompt Then test',[.1,.3,.55,1.5,1.9],[.25,.4,.8,1.8,2.2]),2.5)
    assert result[3] == {'word':'Then','start':1.5,'end':1.8}
    assert result[2]['word']=='prompt.'
    for change in [dict(words=['Missing']),dict(start=[.1,.3,-1,1.5,1.9]),dict(end=[.25,.4,math.inf,1.8,2.2])]:
        with pytest.raises(ValueError): align_words('Read the prompt. Then test.',{**timing('Read the prompt Then test',[.1,.3,.55,1.5,1.9],[.25,.4,.8,1.8,2.2]),**change},2.5)


def sse(*events):
    return '\n\n'.join('data: '+json.dumps(event) for event in events)+'\n\n'


def test_audio_and_timing_are_saved_together_and_stale_timing_is_rejected(tmp_path):
    path=tmp_path/'take.wav'
    chunk={'type':'chunk','data':base64.b64encode(b'\x01\x00'*44100).decode()}
    stamps={'type':'timestamps','word_timestamps':timing('Hello world',[.1,.4],[.3,.8])}
    for events in [(chunk,stamps),(chunk,{'type':'done'}),(chunk,stamps,{'type':'error'})]:
        with pytest.raises(ValueError): save_sse_take(sse(*events),'Hello world.',path)
        assert not path.exists()
    save_sse_take(sse(chunk,stamps,{'type':'done'}),'Hello world.',path)
    words,seconds=load_timing(path,'Hello world.')
    assert seconds==1 and words[-1]['end']==.8
    path.write_bytes(path.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='different audio'): load_timing(path,'Hello world.')


def test_an_elevenlabs_take_is_saved_with_word_timings(tmp_path):
    """ElevenLabs `with-timestamps` (pcm_44100): character timings become the same word timings Cartesia gives."""
    import base64

    from app.services import marketing_voice as mv

    rate = 44100
    pcm = (b"\x10\x00" * int(rate * 1.2))
    text = "Ask Scope now."
    chars = list(text)
    starts = [i * 0.08 for i in range(len(chars))]
    data = {"audio_base64": base64.b64encode(pcm).decode(), "alignment": {"characters": chars, "character_start_times_seconds": starts,
            "character_end_times_seconds": [s + 0.07 for s in starts]}}
    path = tmp_path / "take.wav"
    mv.save_elevenlabs_take(data, text, path)
    words, seconds = mv.load_timing(path, text)
    assert [w["word"] for w in words] == ["Ask", "Scope", "now."] and abs(seconds - 1.2) < 0.01
    assert words[1]["start"] == pytest.approx(0.32) and words[1]["end"] == pytest.approx(8 * 0.08 + 0.07)
    with pytest.raises(ValueError):
        mv.save_elevenlabs_take({"audio_base64": "x"}, text, tmp_path / "bad.wav")
