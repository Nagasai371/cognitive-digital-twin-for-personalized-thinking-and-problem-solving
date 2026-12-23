from typing import Any

import numpy as np


class StrategyPredictor:
    """ML-based strategy predictor using a Decision Tree classifier.

    This is an optional enhancement to the rule-based strategy engine.
    If the model has not been trained or confidence is low (< 0.4),
    it falls back to the rule-based system.
    """

    # Feature order must match what is passed to train() and predict()
    FEATURE_NAMES = [
        "planning_score",
        "debugging_score",
        "persistence_score",
        "exploration_score",
        "verification_score",
        "hint_dependency",
        "strategy_switching",
        "optimization_awareness",
        "time_to_first_attempt",
        "error_rate",
        "hint_frequency",
    ]

    STRATEGY_LABELS = [
        "DIRECT_HINT",
        "CONCEPTUAL_HINT",
        "QUESTION_BASED_GUIDANCE",
        "STEP_BY_STEP_GUIDANCE",
        "DEBUGGING_GUIDANCE",
        "EXAMPLE_BASED_GUIDANCE",
        "NO_INTERVENTION",
    ]

    def __init__(self):
        self._model = None
        self._trained = False

    def train(self, X: list[dict[str, Any]], y: list[str]) -> None:
        """Train the decision tree classifier on (features, strategy) pairs.

        Args:
            X: List of feature dicts. Each dict should have keys matching FEATURE_NAMES.
            y: List of strategy labels (strings).
        """
        from sklearn.tree import DecisionTreeClassifier

        if len(X) < 2:
            return  # Not enough data to train

        # Build feature matrix
        feature_matrix = []
        for features in X:
            row = [features.get(name, 0.0) for name in self.FEATURE_NAMES]
            feature_matrix.append(row)

        X_array = np.array(feature_matrix, dtype=np.float64)
        y_array = np.array(y)

        self._model = DecisionTreeClassifier(
            max_depth=5,
            min_samples_split=2,
            min_samples_leaf=1,
            random_state=42,
        )
        self._model.fit(X_array, y_array)
        self._trained = True

    def predict(self, features: dict[str, Any]) -> tuple[str | None, float]:
        """Predict the best strategy and confidence.

        Returns:
            Tuple of (strategy, confidence). If not trained or confidence < 0.4,
            returns (None, 0.0) to signal fallback to rule-based.
        """
        if not self._trained or self._model is None:
            return None, 0.0

        # Build feature vector
        feature_vector = np.array(
            [[features.get(name, 0.0) for name in self.FEATURE_NAMES]],
            dtype=np.float64,
        )

        # Get predicted strategy
        predicted = self._model.predict(feature_vector)[0]

        # Get probability estimates for confidence
        try:
            probabilities = self._model.predict_proba(feature_vector)[0]
            # Find the index of the predicted class in the model's classes_
            class_indices = {cls: idx for idx, cls in enumerate(self._model.classes_)}
            pred_idx = class_indices.get(predicted, 0)
            confidence = float(probabilities[pred_idx])
        except (AttributeError, IndexError, KeyError):
            confidence = 0.0

        if confidence < 0.4:
            return None, confidence

        return str(predicted), confidence

    def is_trained(self) -> bool:
        """Check if the model has been trained."""
        return self._trained
