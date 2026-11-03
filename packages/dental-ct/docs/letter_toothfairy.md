# Лист авторам ToothFairy2

Надіслано. Відповідь авторів: не заперечують (зафіксовано 28.10.2026). Що з цього випливає —
`docs/licences.md`, розділ «Дозвіл авторів ToothFairy2».

Кому: federico.bolelli@unimore.it, luca.lumetti@unimore.it (контакти з
[toothfairychallenges.github.io/contact](https://toothfairychallenges.github.io/contact/))

---

**Subject:** ToothFairy2 (CC BY-SA) — commercial use of a model trained on the dataset

Dear Dr. Bolelli, dear Dr. Lumetti,

I am a dentist in Ivano-Frankivsk, Ukraine, and I am building clinical decision-support software
for orthodontic treatment planning with clear aligners. Thank you for releasing ToothFairy2 — it is
the only public CBCT dataset with tooth-level FDI annotations of this size and quality.

We would like to train a segmentation model (nnU-Net) on ToothFairy2 and use it, together with our
own clinic data, inside a commercial product. We understand that ToothFairy2 is distributed under
CC BY-SA, and we will cite your CVPR 2025 paper and the challenge in the product documentation.

Could you please confirm:

1. that training a model on ToothFairy2 and using it in a commercial service is permitted;
2. how you interpret the ShareAlike condition for trained model weights. In our setup the model
   runs only on our own servers and the weights are never distributed; the dataset itself and any
   derived annotations are not redistributed either;
3. whether you would prefer any specific attribution wording.

If a separate agreement is needed for commercial use, we would be glad to discuss it.

Kind regards,
Ivan Solovei
Dentist, Ivano-Frankivsk, Ukraine
