# CNN demo fixtures

The PyTorch CNN scripts classify images from scikit-learn's built-in Digits
dataset (8×8 grayscale images) and expose HyperFlow contracts so the app can
measure validation and holdout metrics. Several also support direct Python
runs for a one-off JSON score.

Install dependencies if needed:

```sh
python -m pip install scikit-learn torch
```

The dataset is bundled with scikit-learn, so the script does not download
data. Tier names describe intended configurations; they do not guarantee
score rankings.

`05_hyperflow_contract_cnn.py` is the Digits CNN example adapted to HyperFlow's
custom execution contract. It keeps a 16/32-channel CNN and 25 epochs, while
separating data preparation, model creation, training, and evaluation. Use it
when you want HyperFlow to report measured validation and holdout scores.

`04_bad_cnn.py` is a deliberately weak baseline with only 16 training
examples, a four-channel network, and one epoch. Its bounded `epochs`,
`max_train_samples`, `channels`, `learning_rate`, and `batch_size` parameters
can be tuned by HyperFlow.

All CNN examples in this folder include `HYPERFLOW`, `prepare_data`,
`create_model`, `train`, and `evaluate`. The custom script runs with the
backend user's permissions, so enable contract execution only for code you
trust.
