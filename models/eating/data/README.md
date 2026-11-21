# Data storage and provenance

Store source footage and generated frame caches outside Git, under
`D:\rtdms-data\eating\` on the training workstation. Configure dataset and manifest paths
in `configs/train.yaml`.

Each future manifest entry must identify the source dataset and recording, driver ID, source
timestamp or frame index, activity label, modality and split. Retain links to original
annotations and record transformations such as RGB-to-gray conversion. Keep driver splits
disjoint and preserve the true NIR modality in the provenance.
