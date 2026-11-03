# GPU image for training and inference (RunPod or any CUDA host).
# CUDA 12.8 covers RTX 4090 / 5090, A100 and H100.
#
#   docker build -t <dockerhub-user>/aligner-seg:0.1.0 .
#   docker push <dockerhub-user>/aligner-seg:0.1.0      # then use it as a RunPod template image
FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential git tmux \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/aligner-seg
COPY pyproject.toml README.md ./
COPY src ./src
# torch comes from the base image; the rest are small wheels
RUN pip install -e ".[dev,track]"
COPY configs ./configs
COPY tests ./tests
COPY docs ./docs

# data and runs live on the RunPod network volume
WORKDIR /workspace
CMD ["bash"]
