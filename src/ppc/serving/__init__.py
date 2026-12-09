"""ppc.serving — the code path shared by training (Colab) and the API (Azure), D-050.

The same preprocessing function and the same ONNX encoder file produce the training
features and the served predictions, so there is no train/serve skew by construction.
"""
