"""Avoid re-entering BLASTBufferQueue::mMutex during initial producer setup."""
from pathlib import Path
import argparse

parser = argparse.ArgumentParser()
parser.add_argument('android_root', nargs='?', default='.')
a = parser.parse_args()
p = Path(a.android_root)/'frameworks/native/libs/gui/BLASTBufferQueue.cpp'
s = p.read_text()
start = s.index('void BLASTBufferQueue::initialize() {')
end = s.index('\nBLASTBufferQueue::BLASTBufferQueue(', start)
f = s[start:end]
marker = '// EMERALD: release the initialization lock before the producer callback.'
if marker in f:
    print('BLAST initialization deadlock fix already present')
else:
    old_lock = '    std::lock_guard _lock{mMutex};'
    old_tail = '''    // safe default, most producers are expected to override this
    mProducer->setMaxDequeuedBufferCount(2);

    BQA_LOGV("BLASTBufferQueue created");'''
    # Upgrade the earlier unique_lock version to a lexical lock scope so
    # Clang can verify accesses to the guarded buffer-count fields.
    first_tail = '''    BQA_LOGV("BLASTBufferQueue created");

    // setMaxDequeuedBufferCount can call back into resizeFrameEventHistory.
    // Keep a producer reference, then release mMutex before that callback
    // tries to acquire the same non-recursive mutex.
    auto producer = mProducer;
    _lock.unlock();
    // Safe default, most producers are expected to override this.
    producer->setMaxDequeuedBufferCount(2);'''
    if first_tail in f:
        f = f.replace('    std::unique_lock _lock{mMutex};', old_lock, 1)
        f = f.replace(first_tail, old_tail, 1)
    if f.count(old_lock) != 1 or f.count(old_tail) != 1:
        raise SystemExit('Unexpected BLAST initialization source; review before patching')
    header = 'void BLASTBufferQueue::initialize() {\n'
    body = f[len(header):].rstrip()
    if not body.endswith('}'):
        raise SystemExit('Unexpected initialization function boundary')
    body = body[:-1].rstrip().replace(old_tail, '    BQA_LOGV("BLASTBufferQueue created");', 1)
    indented = '\n'.join('    '+line if line else '' for line in body.splitlines())
    f = (header+'    sp<IGraphicBufferProducer> producer;\n    {\n'+indented+
         '\n        producer = mProducer;\n    }\n\n'
         '    '+marker+'\n'
         '    // setMaxDequeuedBufferCount may re-enter resizeFrameEventHistory.\n'
         '    producer->setMaxDequeuedBufferCount(2);\n}\n')
    p.write_text(s[:start]+f+s[end:])
    print('Scoped BLAST initialization lock before the producer resize callback')
