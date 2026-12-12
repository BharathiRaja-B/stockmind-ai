from time import perf_counter

from app.ml.walk_forward import evaluate_walk_forward


def evaluate_and_train_candidate(model_name, dataset, horizon, n_splits=5,
                                 min_improvement=0.0, artifact_dir="artifacts"):
    """Evaluate candidate out of sample; fit a final artifact only if eligible."""
    started = perf_counter()
    result = evaluate_walk_forward(
        model_name, dataset.X, dataset.y, dataset.timestamps,
        horizon=horizon, n_splits=n_splits, min_improvement=min_improvement,
    )
    elapsed = perf_counter() - started
    artifact = None
    if result.eligible:
        # Fit the deployable candidate on all labeled observations only after
        # out-of-sample eligibility has been established.
        from app.ml.artifacts import save_model
        from app.ml.registry import create_model
        final_model = create_model(model_name)
        final_model.fit(dataset.X, dataset.y)
        artifact = save_model(final_model, model_name, horizon, dataset.feature_names,
                              result.metrics, artifact_dir)
    return {"evaluation": result, "training_seconds": elapsed, "artifact": artifact}
