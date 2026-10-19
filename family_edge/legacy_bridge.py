"""Invoke the restored original play-level pipeline without altering its model code."""
from __future__ import annotations
from pathlib import Path
import subprocess
import sys
from .domain import FamilyError

class FrozenPlayPipeline:
    def __init__(self, source_dir: str | Path): self.source=Path(source_dir).resolve()

    def _execute(self, script: str, arguments: list[str]) -> dict:
        path=self.source/script
        if not path.is_file(): raise FamilyError('Original pipeline source is not restored: '+str(path))
        result=subprocess.run([sys.executable,str(path),*arguments],cwd=self.source,
                              text=True,capture_output=True,check=False,timeout=1800)
        if result.returncode: raise FamilyError(result.stderr[-4000:])
        return {'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,
                'target':'recorded_run_pass_not_game_winner','original_models_modified':False,
                'security_scope':'separate processes; same-user filesystem is not a hostile-code sandbox'}

    def prepare_and_predict(self, originals: list[str], out: str, upstream_hash_file: str | None = None) -> dict:
        args=['--input',*[str(Path(p).resolve()) for p in originals],'--out',str(Path(out).resolve()),'--stop-before-reveal']
        if upstream_hash_file: args += ['--upstream-hashes',str(Path(upstream_hash_file).resolve())]
        return self._execute('ft02_pipeline.py',args)

    def reveal(self, prepared: str, predicted: str, out: str) -> dict:
        return self._execute('ft02_reveal.py',['--prepared',str(Path(prepared).resolve()),
                              '--predicted',str(Path(predicted).resolve()),'--out',str(Path(out).resolve())])
