"""Small, bounded Windows microphone recorder. No optional Python packages.

The waveIn device is polled by the UI; no native callback enters Tk. Output is
exactly the PCM WAV format accepted by dialogue_voice.attach.
"""
import ctypes as C
import io
import sys
import wave
from collections import deque
from ftt.narrative.dialogue_voice import wav_info

RATE=44100
MAX_SECONDS=60
LIMIT=RATE*2*MAX_SECONDS

class WaveFormat(C.Structure):
    _fields_=[('tag',C.c_uint16),('channels',C.c_uint16),('rate',C.c_uint32),('bytes_per_sec',C.c_uint32),('align',C.c_uint16),('bits',C.c_uint16),('extra',C.c_uint16)]

class WaveHeader(C.Structure):
    _fields_=[('data',C.c_void_p),('length',C.c_uint32),('recorded',C.c_uint32),('user',C.c_size_t),('flags',C.c_uint32),('loops',C.c_uint32),('next',C.c_void_p),('reserved',C.c_size_t)]

def pcm_wav(pcm):
    if not pcm or len(pcm)%2 or len(pcm)>LIMIT:raise ValueError('No usable microphone audio was captured.')
    f=io.BytesIO()
    with wave.open(f,'wb') as out:
        out.setparams((1,2,RATE,0,'NONE','not compressed'));out.writeframes(pcm)
    raw=f.getvalue();wav_info(raw);return raw

class Recorder:
    active=None
    def __init__(self):
        self.handle=C.c_void_p();self.buffers=[];self.queue=deque();self.pcm=bytearray();self.closed=False
    def call(self,name,*args):
        result=getattr(self.api,name)(*args)
        if result:
            msg=C.create_unicode_buffer(256);self.api.waveInGetErrorTextW(result,msg,len(msg))
            raise OSError(f'Microphone: {msg.value or name} ({result})')
    def start(self):
        if sys.platform!='win32':raise RuntimeError('Microphone recording currently requires Windows. You can still import a WAV.')
        if Recorder.active is not None:raise RuntimeError('Finish the other voice recording first.')
        self.api=C.WinDLL('winmm');fmt=WaveFormat(1,1,RATE,RATE*2,2,16,0)
        self.api.waveInOpen.argtypes=[C.POINTER(C.c_void_p),C.c_uint,C.POINTER(WaveFormat),C.c_size_t,C.c_size_t,C.c_uint32]
        for name in ('waveInPrepareHeader','waveInUnprepareHeader','waveInAddBuffer'):
            getattr(self.api,name).argtypes=[C.c_void_p,C.POINTER(WaveHeader),C.c_uint]
        for name in ('waveInStart','waveInReset','waveInClose'):
            getattr(self.api,name).argtypes=[C.c_void_p]
        self.api.waveInGetErrorTextW.argtypes=[C.c_uint,C.c_wchar_p,C.c_uint]
        try:
            self.call('waveInOpen',C.byref(self.handle),0xffffffff,C.byref(fmt),0,0,0)
            for _ in range(12):
                buf=C.create_string_buffer(8192);header=WaveHeader(C.addressof(buf),len(buf),0,0,0,0,None,0)
                self.call('waveInPrepareHeader',self.handle,C.byref(header),C.sizeof(header));self.buffers.append((buf,header))
                self.enqueue(buf,header)
            self.call('waveInStart',self.handle);Recorder.active=self
        except Exception:
            self.close();raise
        return self
    def enqueue(self,buf,header):
        self.call('waveInAddBuffer',self.handle,C.byref(header),C.sizeof(header));self.queue.append((buf,header))
    def collect(self,requeue):
        # Only consume completed buffers from the head, preserving recording order.
        while self.queue and self.queue[0][1].flags&1:
            buf,header=self.queue.popleft();n=min(int(header.recorded),int(header.length),LIMIT-len(self.pcm));n-=n%2
            self.pcm.extend(buf.raw[:n])
            if requeue and len(self.pcm)<LIMIT:self.enqueue(buf,header)
        return len(self.pcm)>=LIMIT
    def poll(self):return self.collect(True)
    def stop(self):
        try:
            self.call('waveInReset',self.handle);self.collect(False);return pcm_wav(self.pcm)
        finally:self.close()
    def close(self):
        if self.closed:return
        self.closed=True
        if self.handle.value:
            try:self.api.waveInReset(self.handle)
            finally:
                for _,h in self.buffers:self.api.waveInUnprepareHeader(self.handle,C.byref(h),C.sizeof(h))
                self.api.waveInClose(self.handle)
                self.handle=C.c_void_p()
        if Recorder.active is self:Recorder.active=None
