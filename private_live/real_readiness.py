"""Private research readiness checklist. No network or credentials."""
GATES=("provider_cloud_permission","retention_permission","offline_ml_permission","private_ingress_verified","owner_host_verified","historical_vintage_verified","calendar_verified","corporate_actions_verified","real_holdout_validated","portfolio_risk_validated")
def readiness(evidence):
    # Attestations are inputs for review, never automatic authorization.
    missing=[k for k in GATES if not isinstance(evidence,dict) or evidence.get(k) is not True]
    return {"missing":missing,"attestations_complete":not missing,"independent_verification":False,"cloud_feed_enabled":False,"real_recommendation_enabled":False,"decision":"ABSTAIN"}
