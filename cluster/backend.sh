#!/bin/bash
# Sourced by the step1_2 sbatch scripts after env.sh, with the job's arguments: source cluster/backend.sh "$@"
# Finds "--backend vllm" among them and then switches to the vLLM venv (cluster/setup_vllm.sh).
# 由 step1_2 的 sbatch 脚本在 env.sh 之后 source，并带上作业的参数：source cluster/backend.sh "$@"
# 在参数里找 "--backend vllm"，找到就切换到 vLLM 的 venv（cluster/setup_vllm.sh）。
#
# Sets / 设置：
#     BACKEND   hf or vllm / hf 或 vllm
#     SUFFIX    "" for hf, "_vllm" for vllm: added to the default output names, so a vLLM run never appends
#               to the HF results file (resuming would otherwise skip its questions).
#               hf 为 ""，vllm 为 "_vllm"：加在默认输出文件名上，这样 vLLM 的运行不会追加到 HF 的结果文件里
#               （否则续跑会把那些题当成已完成而跳过）。

BACKEND=hf
prev=""
for arg in "$@"; do
    if [ "$prev" = "--backend" ]; then
        BACKEND="$arg"
    elif [[ "$arg" == --backend=* ]]; then
        BACKEND="${arg#--backend=}"
    fi
    prev="$arg"
done

SUFFIX=""
if [ "$BACKEND" = "vllm" ]; then
    SUFFIX="_vllm"
    # env.sh activated the main venv; switch to the vLLM one.   env.sh 激活了主 venv；换成 vLLM 的。
    deactivate 2>/dev/null || true
    source "$MYDATA/venv-vllm/bin/activate"
    # vLLM and Triton compile kernels and cache them; keep those caches out of the small home folder.
    # vLLM 和 Triton 会编译并缓存计算内核；把缓存放到个人数据文件夹，不占 home 的小空间。
    export VLLM_CACHE_ROOT="$MYDATA/vllm_cache"
    export TRITON_CACHE_DIR="$MYDATA/triton_cache"
fi
echo "Backend: $BACKEND ($(which python))"
