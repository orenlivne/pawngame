"""Tests for checkpointing of the depth-to-win search (--ckpt / --resume).

A search interrupted after a checkpoint and resumed from it must return the
same depth, and a checkpoint must be refused by a search with other parameters.
"""
import os
import re
import subprocess
import time

import pytest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CPP_SRC = os.path.join(REPO, "src", "cpp", "pawnsolver_par.cpp")
CPP_BIN = os.path.join(REPO, "src", "cpp", "pawnsolver_par")
FEN = "8/pppp4/8/8/1P6/8/P1PP4/8 b - b3"   # four pawns, after 1.b4
BASE = ["4", "loss", "--colorsym", "--dtw", "--bits=22", "--fen=" + FEN]


@pytest.fixture(scope="module")
def cpp_bin():
    if not os.path.exists(CPP_BIN) or os.path.getmtime(CPP_BIN) < os.path.getmtime(CPP_SRC):
        r = subprocess.run(["clang++", "-O3", "-std=c++17", "-pthread", "-o", CPP_BIN, CPP_SRC],
                           capture_output=True, text=True)
        if r.returncode != 0:
            pytest.skip("clang++ build failed: %s" % r.stderr)
    return CPP_BIN


def _depth(out):
    return int(re.search(r"wins in (\d+) plies", out).group(1))


def test_checkpoint_then_resume_gives_same_depth(cpp_bin, tmp_path):
    ck = str(tmp_path / "ck.bin")
    full = subprocess.run([cpp_bin] + BASE, capture_output=True, text=True, check=True)
    run = subprocess.run([cpp_bin] + BASE + ["--ckpt=" + ck, "--ckpt-every=0"], capture_output=True, text=True, check=True)
    assert _depth(run.stdout) == _depth(full.stdout)
    assert os.path.exists(ck) and not os.path.exists(ck + ".tmp")
    nexts = [int(x) for x in re.findall(r"checkpoint written, next d=(\d+)", run.stderr)]
    assert nexts and nexts == sorted(nexts)
    res = subprocess.run([cpp_bin] + BASE + ["--resume=" + ck], capture_output=True, text=True, check=True)
    assert "resumed from" in res.stderr
    assert _depth(res.stdout) == _depth(full.stdout)
    assert re.search(r"resumed from .* at d=(\d+)", res.stderr).group(1) == str(nexts[-1])


def test_resume_after_kill_mid_search(cpp_bin, tmp_path):
    ck = str(tmp_path / "ck.bin")
    full = subprocess.run([cpp_bin] + BASE, capture_output=True, text=True, check=True)
    p = subprocess.Popen([cpp_bin] + BASE + ["--ckpt=" + ck, "--ckpt-every=0"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 30
    while not os.path.exists(ck) and time.time() < deadline:
        time.sleep(0.01)
    p.kill(); p.wait()
    if not os.path.exists(ck):
        pytest.skip("search finished before a checkpoint was observed")
    res = subprocess.run([cpp_bin] + BASE + ["--resume=" + ck], capture_output=True, text=True, check=True)
    assert _depth(res.stdout) == _depth(full.stdout)


@pytest.mark.parametrize("change", [["--bits=23"], ["draw"], ["--noep"], ["--ranks=7"]])
def test_resume_refuses_other_search(cpp_bin, tmp_path, change):
    ck = str(tmp_path / "ck.bin")
    subprocess.run([cpp_bin] + BASE + ["--ckpt=" + ck, "--ckpt-every=0"], capture_output=True, text=True, check=True)
    args = list(BASE)
    if change == ["draw"]:
        args[1] = "draw"
    elif change[0].startswith("--bits"):
        args = [a for a in args if not a.startswith("--bits")] + change
    else:
        args += change
    r = subprocess.run([cpp_bin] + args + ["--resume=" + ck], capture_output=True, text=True)
    assert r.returncode == 4 and "does not match" in r.stderr


def test_no_checkpoint_before_interval(cpp_bin, tmp_path):
    ck = str(tmp_path / "ck.bin")
    subprocess.run([cpp_bin] + BASE + ["--ckpt=" + ck, "--ckpt-every=3600"], capture_output=True, text=True, check=True)
    assert not os.path.exists(ck)
