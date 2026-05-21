# Ground AI — tunable parameters (Phase 3).
# Adjust after first 100 topics per MASTER_SPEC Phase 10.1.

TOPIC_DETECTION_DAYS = 7
HDBSCAN_MIN_CLUSTER_SIZE = 3
HDBSCAN_MIN_SAMPLES = 2
TOPIC_MERGE_THRESHOLD = 0.85       # embedding similarity to merge into existing topic
NOISE_ASSIGNMENT_THRESHOLD = 0.75  # similarity to assign noise item to existing topic
CLUSTER_SAMPLE_SIZE = 5            # items to sample per cluster for LLM naming
