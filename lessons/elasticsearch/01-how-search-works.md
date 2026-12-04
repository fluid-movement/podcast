---
title: "How Elasticsearch finds your documents"
series: Elasticsearch
episode: 1
length: 12min
prompt: |
  First episode of the series: set up the mental model everything else builds on.
  Compare to relational databases where it helps (I know SQL and indexes well).
  End by teasing episode 2, mappings and analyzers.
---

# How Elasticsearch finds your documents

## What Elasticsearch is
- Distributed search and analytics engine built on Apache Lucene
- Stores JSON documents in indices; talks REST
- Near real-time: documents become searchable after a refresh (default every 1s)

## The inverted index
- Maps each term to the list of documents (postings) that contain it
- Contrast: a B-tree index in a relational DB maps a column value to rows; great for exact/range lookups,
  bad for "find documents containing these words"
- Text is analyzed before indexing: tokenized, lowercased, sometimes stemmed
- The same analysis runs on the query text, so "Running" can match "run"
- Segments are immutable; updates = new doc + old one marked deleted; merges clean up

## Relevance scoring
- `_search` returns hits sorted by `_score`
- Default similarity is BM25: term frequency (saturating), inverse document frequency, field-length normalization
- Rare terms count more; repeating a word gives diminishing returns; short fields that match rank higher

## Shards and replicas
- An index is split into primary shards (each a Lucene index); replicas are copies for HA and read throughput
- A search fans out to one copy of every shard, each returns its top hits, the coordinating node merges them
- Number of primary shards is fixed at index creation (reindex/split to change)

## Queries vs filters
- Query context: "how well does it match" → scored
- Filter context: yes/no → not scored, cacheable, faster
- Use filters for exact values (status, dates, IDs), queries for full text
