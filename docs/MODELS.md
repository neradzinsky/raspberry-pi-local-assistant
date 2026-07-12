# Initial local models

Both files use the official Qwen2.5 1.5B instruction-tuned GGUF release and work with `llama.cpp` on Linux ARM64. They are intentionally small enough for the Raspberry Pi 5 while leaving RAM and storage for the rest of the appliance.

| Profile | File name | Approximate download | When to use it |
| --- | --- | ---: | --- |
| Fast | `qwen2.5-1.5b-instruct-q3_k_m.gguf` | 924 MB | Lower memory use and slightly faster responses. |
| Balanced (default) | `qwen2.5-1.5b-instruct-q4_k_m.gguf` | 1.12 GB | Best initial balance of quality and Pi-friendly size. |

Put both files in the `models/` directory. The active file is selected by `MODEL_FILENAME` in `.env`; restart only the model service after changing it:

```text
docker compose up -d model
```

The server automatically uses the model's embedded chat template. Start with the balanced profile and benchmark it on the Pi before considering larger models.
