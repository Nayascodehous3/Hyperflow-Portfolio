# Gradient Boosting demo fixtures

These two standalone scripts compare a stronger and deliberately under-trained
`GradientBoostingClassifier` on scikit-learn's built-in Wine dataset. Each
prints a JSON object with the same metrics as the QDA and SGD fixtures:
accuracy, weighted precision, weighted recall, and weighted F1.

Run either script from this folder:

```sh
python good_gradient_boosting.py
python bad_gradient_boosting.py
```

The labels describe the intended settings, not guaranteed score rankings.
Compare the emitted results; scores can depend on library versions and data.
