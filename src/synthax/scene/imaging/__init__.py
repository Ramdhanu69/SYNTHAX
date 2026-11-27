"""Turn a top-down image (PNG) into a scene: decode, threshold, label, cover with boxes.

Pure Python plus numpy; nothing here imports PyBullet except ``fromimage`` (it plans
routes with ``synthax.scene.raster``).
"""
