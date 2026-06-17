"""Phase 5 labeled query set: ~10 single-hop + ~10 multi-hop queries.

`expected_paper_ids` is the retrieval ground truth:
  - multi-hop: computed directly via backend.retrieval (papers_citing_both /
    citation_lineage) -- a deterministic graph traversal IS the correct answer
    to "papers that cite both X and Y" / "papers that cite X directly". There
    is no other source of truth for a relational query like this.
  - single-hop: top-5 by cited_by_count among papers whose TITLE contains a
    topic keyword -- independent of both the embedding model and the graph,
    so it's a fair test of whether vector search surfaces the obviously
    relevant papers. Two single-hop queries deliberately name a specific paper
    (testing that the classifier correctly keeps these on the vector-only path
    rather than triggering the graph).

`expected_answer_summary` is the reference description handed to the LLM judge
for answer-correctness scoring (LLM-judged, not ground truth).
"""

QUERY_SET = [
    # ---------------- SINGLE-HOP (10) ----------------
    {
        "id": "single_1",
        "bucket": "single-hop",
        "query": "What is the main contribution of 'Attention Is All You Need'?",
        "expected_paper_ids": ["W2626778328"],
        "expected_answer_summary": (
            "Should describe the Transformer architecture, based purely on "
            "(self-)attention, dispensing with recurrence and convolutions, "
            "introduced in 'Attention Is All You Need'."
        ),
    },
    {
        "id": "single_2",
        "bucket": "single-hop",
        "query": (
            "What approach does 'Deep Residual Learning for Image Recognition' "
            "use to train very deep networks?"
        ),
        "expected_paper_ids": ["W2194775991"],
        "expected_answer_summary": (
            "Should describe residual learning / skip (shortcut) connections "
            "(ResNet) that make it easier to train much deeper networks."
        ),
    },
    {
        "id": "single_3",
        "bucket": "single-hop",
        "query": "What papers in this corpus discuss BERT-based language models?",
        "expected_paper_ids": ["W2978017171", "W2936695845", "W2966715458", "W2980708516", "W3008110149"],
        "expected_answer_summary": (
            "Papers about BERT-based models, e.g. DistilBERT, BERTScore, "
            "ViLBERT, fine-tuning BERT for text classification, AraBERT."
        ),
    },
    {
        "id": "single_4",
        "bucket": "single-hop",
        "query": "What papers in this corpus survey or propose methods for object detection?",
        "expected_paper_ids": ["W2988916019", "W3159196909", "W2890715498", "W2990578161", "W3170778815"],
        "expected_answer_summary": (
            "Object detection surveys and methods, e.g. generic object "
            "detection survey(s), a survey of modern deep-learning object "
            "detection models, relation distillation networks for video object "
            "detection, a transformer-based detector (YOLOS)."
        ),
    },
    {
        "id": "single_5",
        "bucket": "single-hop",
        "query": "What papers in this corpus apply deep learning to time series forecasting or classification?",
        "expected_paper_ids": ["W2892035503", "W3160936371", "W3002709689", "W3040211378", "W3152753009"],
        "expected_answer_summary": (
            "Time-series deep-learning papers, e.g. a time-series "
            "classification review, an attention-based TCN, a Transformer for "
            "time series forecasting, LSTM robustness for multi-step "
            "forecasting, RTFN."
        ),
    },
    {
        "id": "single_6",
        "bucket": "single-hop",
        "query": "What papers in this corpus relate to protein structure prediction?",
        "expected_paper_ids": ["W3177828909", "W3166142427", "W3162614523", "W3019745511", "W3088578860"],
        "expected_answer_summary": (
            "Protein-related ML papers, e.g. AlphaFold, learning the protein "
            "language, machine learning in protein structure prediction, "
            "compound-protein interaction prediction (MONN), protein design "
            "with deep graph neural networks."
        ),
    },
    {
        "id": "single_7",
        "bucket": "single-hop",
        "query": "What papers in this corpus discuss sequential or session-based recommendation?",
        "expected_paper_ids": ["W2996931760", "W3133849783", "W3206127589", "W2994850640", "W3035666843"],
        "expected_answer_summary": (
            "Sequential/session-based recommendation papers, e.g. "
            "time-interval-aware self-attention for sequential recommendation, "
            "contrastive learning for sequential recommendation, "
            "representation degeneration, behavior sequence transformer, "
            "sequential hypergraphs."
        ),
    },
    {
        "id": "single_8",
        "bucket": "single-hop",
        "query": "What papers in this corpus apply transformers to video understanding?",
        "expected_paper_ids": ["W3126721948", "W2806331055", "W3043840704", "W3154596443", "W3196204467"],
        "expected_answer_summary": (
            "Transformer-based video understanding papers, e.g. 'Is "
            "Space-Time Attention All You Need' (TimeSformer), Videos as "
            "Space-Time Region Graphs, a multi-modal transformer for video "
            "retrieval, VATT, video face-forgery detection."
        ),
    },
    {
        "id": "single_9",
        "bucket": "single-hop",
        "query": "What papers in this corpus use transformers for medical image segmentation?",
        "expected_paper_ids": ["W3160284783", "W3203841574", "W3204255739", "W3204614423", "W3106906018"],
        "expected_answer_summary": (
            "Transformer-based medical image segmentation papers, e.g. "
            "Swin-Unet, TransBTS, CoTr, UTNet, a few-shot segmentation "
            "prototype network."
        ),
    },
    {
        "id": "single_10",
        "bucket": "single-hop",
        "query": "What papers in this corpus discuss neural machine translation?",
        "expected_paper_ids": ["W1902237438", "W2525778437", "W3107826490", "W2594990650", "W2767206889"],
        "expected_answer_summary": (
            "Neural machine translation papers, e.g. 'Effective Approaches to "
            "Attention-based Neural Machine Translation', Google's NMT system, "
            "multilingual denoising pretraining, an exploration of NMT "
            "architectures, non-autoregressive NMT."
        ),
    },

    # ---------------- MULTI-HOP (10) ----------------
    {
        "id": "multi_1",
        "bucket": "multi-hop",
        "query": (
            "Which papers in this corpus cite both 'Attention Is All You Need' "
            "and 'Deep Residual Learning for Image Recognition'?"
        ),
        "expected_paper_ids": ["W3177828909", "W3094502228", "W3152893301", "W2892035503", "W2988916019"],
        "expected_answer_summary": (
            "Papers citing both 'Attention Is All You Need' and the ResNet "
            "paper, e.g. AlphaFold, the Vision Transformer (ViT), a GNN "
            "review, a time-series classification review, an object "
            "detection survey."
        ),
    },
    {
        "id": "multi_2",
        "bucket": "multi-hop",
        "query": (
            "Which papers cite both 'Attention Is All You Need' and 'An Image "
            "is Worth 16x16 Words: Transformers for Image Recognition at "
            "Scale', bridging NLP and vision transformer research?"
        ),
        "expected_paper_ids": ["W3175515048", "W3126721948", "W3116489684", "W3160694286", "W3171087525"],
        "expected_answer_summary": (
            "Bridge papers citing both the original Transformer paper and the "
            "Vision Transformer (ViT) paper, e.g. PVT v2, TimeSformer ('Is "
            "Space-Time Attention All You Need'), DeiT, Conformer, CoAtNet."
        ),
    },
    {
        "id": "multi_3",
        "bucket": "multi-hop",
        "query": (
            "Which papers cite both 'Attention Is All You Need' and "
            "'Effective Approaches to Attention-based Neural Machine "
            "Translation'?"
        ),
        "expected_paper_ids": ["W2805516822", "W2888358068", "W3047855151", "W2809583854", "W2798649495"],
        "expected_answer_summary": (
            "Papers citing both 'Attention Is All You Need' and 'Effective "
            "Approaches to Attention-based Neural Machine Translation', e.g. "
            "Relational inductive biases / graph networks, Attention gated "
            "networks, Earthquake transformer, DeepInf, Deep Learning for "
            "Entity Matching."
        ),
    },
    {
        "id": "multi_4",
        "bucket": "multi-hop",
        "query": (
            "Which papers cite both 'Deep Residual Learning for Image "
            "Recognition' and 'An Image is Worth 16x16 Words: Transformers for "
            "Image Recognition at Scale'?"
        ),
        "expected_paper_ids": ["W3175515048", "W3116489684", "W3160694286", "W3171087525", "W3204614423"],
        "expected_answer_summary": (
            "Papers citing both ResNet and ViT -- vision-transformer hybrid "
            "architectures: PVT v2, DeiT, Conformer, CoAtNet, UTNet."
        ),
    },
    {
        "id": "multi_5",
        "bucket": "multi-hop",
        "query": (
            "Which papers cite both 'Attention Is All You Need' and "
            "'DistilBERT, a distilled version of BERT: smaller, faster, "
            "cheaper and lighter'?"
        ),
        "expected_paper_ids": ["W3011574394", "W3198659451", "W3184735396", "W3190730109", "W3170647102"],
        "expected_answer_summary": (
            "Papers citing both 'Attention Is All You Need' and DistilBERT -- "
            "NLP pretrained-model surveys and related work: pretrained-model "
            "surveys (x2), Align before Fuse, an intro to deep learning in "
            "NLP, an efficient deep learning survey."
        ),
    },
    {
        "id": "multi_6",
        "bucket": "multi-hop",
        "query": "What papers directly cite 'Attention Is All You Need'?",
        "expected_paper_ids": ["W3177828909", "W3094502228", "W2981731882", "W3152893301", "W2978017171"],
        "expected_answer_summary": (
            "Papers that directly cite 'Attention Is All You Need', e.g. "
            "AlphaFold, the Vision Transformer (ViT), an explainable-AI (XAI) "
            "survey, a GNN review, DistilBERT."
        ),
    },
    {
        "id": "multi_7",
        "bucket": "multi-hop",
        "query": "What papers directly cite 'Deep Residual Learning for Image Recognition'?",
        "expected_paper_ids": ["W3177828909", "W3094502228", "W2626778328", "W3152893301", "W2892035503"],
        "expected_answer_summary": (
            "Papers that directly cite the ResNet paper, e.g. AlphaFold, ViT, "
            "'Attention Is All You Need' itself, a GNN review, a time-series "
            "classification review."
        ),
    },
    {
        "id": "multi_8",
        "bucket": "multi-hop",
        "query": (
            "What papers directly cite 'An Image is Worth 16x16 Words: "
            "Transformers for Image Recognition at Scale'?"
        ),
        "expected_paper_ids": ["W3175515048", "W3126721948", "W3116489684", "W3160694286", "W3171087525"],
        "expected_answer_summary": (
            "Papers that directly cite the Vision Transformer (ViT) paper: "
            "PVT v2, TimeSformer, DeiT, Conformer, CoAtNet."
        ),
    },
    {
        "id": "multi_9",
        "bucket": "multi-hop",
        "query": (
            "What papers directly cite 'DistilBERT, a distilled version of "
            "BERT: smaller, faster, cheaper and lighter'?"
        ),
        "expected_paper_ids": ["W3011574394", "W3198659451", "W3184735396", "W3190730109", "W3170647102"],
        "expected_answer_summary": (
            "Papers that directly cite DistilBERT: pretrained-model surveys "
            "(x2), Align before Fuse, an intro to deep learning in NLP, an "
            "efficient deep learning survey."
        ),
    },
    {
        "id": "multi_10",
        "bucket": "multi-hop",
        "query": (
            "Which papers cite both 'Attention Is All You Need' and 'Graph "
            "neural networks: A review of methods and applications'?"
        ),
        "expected_paper_ids": ["W3097300053", "W3175925542", "W2944143243"],
        "expected_answer_summary": (
            "Papers citing both 'Attention Is All You Need' and the GNN review "
            "paper: a GNN-in-recommender-systems survey, a spatial-temporal "
            "GNN traffic-forecasting overview, Deep Closest Point "
            "(point-cloud registration)."
        ),
    },
]
