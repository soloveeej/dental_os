# Verify model/library licenses

- Тип агента: `general-purpose`
- Хід чату: 1-1

## Промпт (дослівно)

````text
Task: verify licenses for software, model code and pretrained weights that may be used in a COMMERCIAL, closed-source, server-side medical imaging product (SaaS for dentists; EU + Ukraine). For each item, find the authoritative source (official GitHub LICENSE file, official model card / checkpoint license notice, or official docs page) and report:
- code license (SPDX id if possible)
- pretrained weights/checkpoint license if different from the code (and any training-data restriction the authors themselves note)
- commercial use: YES / NO / CONDITIONAL (state the condition, e.g. acceptable-use policy, attribution, share-alike, non-commercial, research only)
- the source URL(s) you actually opened
Rules: do not answer from memory — if you cannot open/confirm the source, write NOT VERIFIED. Be concise. Use WebSearch/WebFetch; for GitHub you may also use `gh api repos/<owner>/<repo>/license` via Bash if available.
Final answer: one markdown table (columns: item | code license | weights license | commercial | notes | URL), followed by ≤10 bullets on pitfalls for a commercial medical product. Keep it under ~1500 words.

Items:
1. Segment Anything (SAM v1) — github.com/facebookresearch/segment-anything (code + checkpoints)
2. SAM 2 / SAM 2.1 — github.com/facebookresearch/sam2 (code + checkpoints; note any BSD-3 parts)
3. SAM 3 (Meta, released around Nov 2025) — license name, whether commercial use is allowed, any acceptable-use restrictions
4. DINOv2 — github.com/facebookresearch/dinov2 (code + weights)
5. DINOv3 (Meta, Aug 2025) — license name and commercial-use terms
6. MediaPipe (github.com/google-ai-edge/mediapipe) code license; license of the Face Landmarker model (face_landmarker.task / Face Mesh V2 model card); license of the Selfie Multiclass Segmentation model (model card)
7. Detectron2 (code + model zoo weights)
8. Mask2Former (facebookresearch/Mask2Former)
9. MMDetection (incl. RTMDet) and MMPose (incl. RTMPose) — code license; any note on pretrained weights
10. ViTPose (ViTAE-Transformer/ViTPose)
11. HRNet-Facial-Landmark-Detection (HRNet org) and HRNet ImageNet-pretrained weights (HRNet/HRNet-Image-Classification)
12. RT-DETR (lyuwenyu/RT-DETR), D-FINE (Peterande/D-FINE), RF-DETR (roboflow/rf-detr — check whether all model sizes share the same license)
13. Ultralytics YOLO (v8 / YOLO11) — AGPL-3.0 and enterprise license
14. MedSAM (bowang-lab/MedSAM) code + weights
15. PyTorch3D
16. nvdiffrast (NVlabs/nvdiffrast)
17. NVIDIA Kaolin
18. Open3D; OpenCV 4.x; ONNX Runtime; timm (code; note that weight licenses vary)
19. SegFormer (NVlabs/SegFormer) and Hugging Face weights nvidia/mit-b0…b5 / nvidia/segformer-*
20. LightGlue (cvg/LightGlue), SuperPoint weights used with it, ALIKED, DISK
21. LaMa inpainting (advimman/lama) code + big-lama weights (and Places2 training-data terms)
22. pillow-heif, libheif, libde265
23. CVAT (cvat-ai/cvat) self-hosted; Label Studio Community Edition
24. MLflow; DVC
25. lensfun — library license and lens database license
26. ConvNeXt (facebookresearch/ConvNeXt) code + weights; MAE (facebookresearch/mae) pretrained weights
27. pyrender
28. OpenCV ArUco module (where it lives in OpenCV 4.7+ and its license)
````
