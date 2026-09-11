# Final Whole-Branch Review Fix Report

## Fix pass

Implemented all Critical and Important findings:

- Raised the Python floor to 3.9 and postponed `alaw.py` annotations.
- Added NumPy to the `dev` and `listen` extras without changing core deps.
- Retained and monitored the audio processor task.
- Bound `listen` v1 to the first discovered camera and logged ignored cameras.
- Added real A-law decode/VAD/pipeline and Ollama history seam tests.
- Kept packet draining independent of STT/chat with a bounded single worker.
- Always configured logging for `audio`, and documented both audio consumers.

### TDD RED

```text
$ .venv/bin/pytest tests_py/test_listen_pipeline.py tests_py/test_ollama_chat.py -q
..F....                                                                  [100%]
TypeError: _process_audio() got an unexpected keyword argument 'transcribe'
1 failed, 6 passed in 0.34s
```

### Focused GREEN

```text
$ .venv/bin/pytest tests_py/test_listen_pipeline.py tests_py/test_ollama_chat.py -q
.......                                                                  [100%]
7 passed in 0.28s
```

### Full verification

```text
$ .venv/bin/pytest tests_py -q
...............................                                          [100%]
31 passed in 0.37s

$ .venv/bin/python - <<'PY'
import ast
from pathlib import Path
for path in Path('cam_reverse').glob('*.py'):
    ast.parse(path.read_text(), filename=str(path), feature_version=(3, 9))
print('Python 3.9 syntax check passed')
PY
Python 3.9 syntax check passed

$ git diff --check
# no output
```

IDE diagnostics reported no linter errors in the changed Python and test files.

## Concerns

None blocking. When STT/chat is busy, the bounded worker retains one pending
utterance and logs if additional completed utterances must be dropped.
