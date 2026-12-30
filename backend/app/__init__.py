import os

# ONNX Runtime (used for reading pictures) can send usage data to Microsoft and has this turned on by default.
# It must be off before the library is loaded, so it is set here, where every part of MedPlain passes first.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
