# CNN demo fixtures

These four standalone PyTorch CNN scripts classify images from scikit-learn's
built-in Digits dataset (8×8 grayscale images). They print JSON with accuracy,
weighted precision, weighted recall, and weighted F1. The examples vary model
size and training epochs.

Install dependencies if needed:

```sh
python -m pip install scikit-learn torch
```

Run a fixture from this folder, for example `python 01_perfect_cnn.py`. The
dataset is bundled with scikit-learn, so the script does not download image
data. Tier names describe intended configurations; they do not guarantee
score rankings.

`04_bad_cnn.py` is also a HyperFlow execution-contract example. Its default
settings use only 16 training examples, a four-channel network, and one epoch
to create an intentionally weak measured baseline. The script exposes bounded
`epochs`, `max_train_samples`, `channels`, `learning_rate`, and `batch_size`
parameters so HyperFlow can suggest and test stronger settings.
