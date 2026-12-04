---
title: How Elasticsearch finds your documents
series: Elasticsearch
notes_hash: 8f88981436570dcb
generated_by: claude
---

## Why search needs a different kind of index

Imagine you run an online shop with a few million product descriptions. A customer types "waterproof running shoes" into the search box. You know SQL well, so your first idea might be a query with LIKE and a wildcard on each side of every word. That works on a small table. On millions of rows it scans every one of them. It doesn't know that "running" and "run" are related. And it can't tell you which product is the best match. It only tells you which ones match at all.

Elasticsearch was built for this problem. It's a distributed search and analytics engine, built on top of a Java library called Apache Lucene. You store JSON documents in it, you talk to it over a REST API, and it finds the most relevant documents for a piece of text, fast.

This is the first episode in the series, so we'll build the mental model that everything else rests on. By the end, you'll be able to explain three things. First, how an inverted index finds documents by the words they contain. Second, how Elasticsearch decides which results come first. Third, how a search runs across a cluster of machines, and when to use a filter instead of a query.

Let's start with the vocabulary. In Elasticsearch, a document is one JSON object, like one product. An index is a named collection of similar documents, like a products index. If you want a rough SQL comparison, an index is a bit like a table and a document is a bit like a row. Keep that comparison loose, though. The way the data is stored underneath is very different, and that difference is the whole story of this episode.

## The inverted index

You already know how a B-tree index works in a relational database. It maps a column value to the rows that hold that value. It's sorted, so it's great for exact lookups and ranges. Find the customer with this ID. Find all orders between March and June. But a B-tree on a description column doesn't help with "find every row that contains the word waterproof somewhere in the middle". The value is the whole string, and the word you want is buried inside it.

An inverted index flips that around. Instead of going from a document to its contents, it goes from each word to the documents that contain it. Think of the index at the back of a textbook. You look up "photosynthesis", and it gives you the page numbers. You don't read the whole book.

In Elasticsearch, each word in that index is called a term. The list of documents for a term is called a postings list. So the term "waterproof" points to a postings list of, say, documents four, nineteen, and two hundred and six. The term "shoes" points to its own list. To answer "waterproof shoes", Elasticsearch looks up both terms and combines their lists. It never touches documents that contain neither word. That's why it's fast.

Now, a key detail. Before text goes into the inverted index, it's analyzed. Analysis is a small pipeline that turns raw text into terms. It usually splits the text into words, which is called tokenizing. It lowercases them. And sometimes it stems them, which means cutting words down to a root form, so "running" and "runs" both become "run".

Here's the clever part. The same analysis runs on the query text too. So when the customer types "Running" with a capital R, the query becomes the term "run". The product description that said "great for runs" was also stored under "run". They meet in the middle, and the document matches. Neither side had to match the other's exact spelling.

One more thing about how this index is stored on disk. Lucene writes the index in pieces called segments, and segments are immutable. Once written, they never change. So what happens when you update a document? Elasticsearch doesn't edit it in place. It writes a whole new version of the document into a new segment, and marks the old one as deleted. Over time, in the background, small segments get merged into bigger ones, and the deleted documents are finally dropped.

This also explains a phrase you'll hear a lot: near real-time. A newly indexed document isn't searchable right away. It becomes searchable after a refresh, which opens a new segment for searching. By default that happens about once a second. So if you write a document and search for it immediately, you might not find it for up to a second. That's normal, not a bug.

So the core idea of this section is this: Elasticsearch finds documents by looking up analyzed terms in an inverted index, rather than scanning the text.

Here's a question to think about. Suppose the analysis lowercased and stemmed the documents when they were indexed, but the query text was left exactly as the user typed it. What would go wrong?

[pause 4s]

Searches would quietly miss things. The index only contains lowercase, stemmed terms like "run". A query for "Running" with a capital R would look up a term that doesn't exist in the index, and find nothing. That's why the same analysis runs on both sides. It makes sure the query and the documents speak the same language.

## Relevance scoring

So far we've found the documents that match. But which one should come first? In SQL, a WHERE clause gives you a set. Rows either match or they don't. Unless you add an ORDER BY, there's no idea of a better or worse match.

Elasticsearch is different. When you send a request to the underscore search endpoint, you get back hits sorted by a number called the underscore score. A higher score means a more relevant document. That score is calculated for every matching document, for every query.

The default formula is called BM25, short for Best Matching 25. You don't need the maths. You need the three intuitions behind it.

The first is term frequency. If a document mentions "waterproof" several times, it's probably more about waterproofing than a document that mentions it once. But this effect saturates. The second mention helps a lot, the tenth barely helps at all. That stops someone from ranking first just by repeating a keyword fifty times.

The second is inverse document frequency. That's a mouthful, but the idea is simple: rare terms matter more. In a shoe shop, almost every product contains the word "shoes". Matching it tells you very little. But "waterproof" appears in only a few products. Matching it is a strong signal. So BM25 gives more weight to rare terms and less weight to common ones.

The third is field length. A match in a short field counts for more than a match in a long one. If a product title is just "Waterproof Trail Shoes", that word is a big part of the title. If "waterproof" appears once in a three-page description, it's a small part of the text. So the short field ranks higher.

Put together: rare words count more, repeating a word gives diminishing returns, and short fields that match rank higher.

Here's a question. A customer searches for "the waterproof shoes". Why doesn't the word "the" swamp the results, even though it appears in almost every document?

[pause 4s]

Because of inverse document frequency. A word that appears almost everywhere is a weak signal, so it gets very little weight. Nearly every document gets the same tiny bit of score from "the", so it hardly changes the ranking. The rare word "waterproof" does most of the work.

## Shards and replicas

Now let's zoom out from a single index to a cluster of machines. Elasticsearch is distributed, and the unit of distribution is the shard.

When you create an index, it's split into a number of primary shards. Each shard is a complete Lucene index of its own, with its own inverted index and its own segments. Every document lives in exactly one primary shard. If you have five primary shards, your products are spread across five independent Lucene indexes, which can live on different machines.

Each primary shard can also have replicas. A replica is a full copy of a primary shard, kept on a different node. Replicas give you two things. High availability, because if a node dies, a copy of its data still exists elsewhere. And more read throughput, because searches can be served by either the primary or any replica.

So what happens when you run a search? The node that receives your request becomes the coordinating node. It sends the query to one copy of every shard, either the primary or a replica. Each shard searches its own inverted index, scores its own matches, and returns its best hits. Then the coordinating node merges those lists into one final ranking, and fetches the full documents for the top results. It's a scatter and gather. Fan out to every shard, then combine.

If you're thinking in SQL terms, this is a bit like partitioning a table across servers, and running the query on every partition in parallel.

There's one rule here that trips people up. The number of primary shards is fixed when you create the index. Every document is routed to a shard based on a calculation that depends on that number. Change the number, and documents would end up in the wrong place. So to change it, you create a new index and reindex your data into it, or use a split operation. The number of replicas, by contrast, you can change at any time.

So the key idea: an index is spread across shards, each search fans out to one copy of every shard, and the results are merged.

A question. Why can you add replicas whenever you like, but not change the number of primary shards?

[pause 4s]

Because replicas are just copies. Adding one doesn't change where any document lives. The primary shard count decides which shard each document is stored in. If you changed it, the routing would point to different shards, and existing documents couldn't be found. So that number has to stay fixed for the life of the index.

## Queries versus filters

One last piece of the model. Not every condition in a search is about relevance. Some are plain yes or no questions.

Elasticsearch has two contexts for this. In query context, the question is "how well does this document match?" Every matching document gets a score. This is what you want for full text, like the customer's search for "waterproof running shoes".

In filter context, the question is simply "does this document match, yes or no?" There's no score at all. Think of conditions like "status is in stock", "price is under a hundred", or "added in the last thirty days". A product isn't more or less in stock. It either is or it isn't.

Filters are faster for two reasons. They skip the scoring work entirely. And because the answer doesn't depend on scores, Elasticsearch can cache the result and reuse it for later searches with the same filter.

In SQL terms, a filter is your WHERE clause. The query is the part SQL doesn't really have, the part that ranks. A typical search combines both: a full-text query on the title and description, with filters on stock status and price.

The rule of thumb is simple. Use filters for exact values, like statuses, dates, and IDs. Use queries for full text.

A question. You put "status equals in stock" in query context instead of filter context. You still get the right documents. So what's the harm?

[pause 4s]

Two things. You lose speed, because it gets scored and can't be cached as well. And the status match now adds to the score, so it can nudge the ranking even though it has nothing to do with relevance. A filter keeps it out of the score entirely.

## Recap and what's next

Let's pull it together. Elasticsearch stores JSON documents in indices, and finds them using an inverted index that maps each term to the documents containing it. Text is analyzed into terms when it's stored, and the same analysis runs on the query, so the two match. Segments are immutable, and new documents become searchable after a refresh, about once a second by default.

Matches are ranked by BM25. Rare terms count more, repetition gives diminishing returns, and short fields that match rank higher. An index is split into primary shards with replicas, and every search fans out to one copy of each shard before the results are merged. And you use filters for yes or no conditions, and queries for anything that should be scored.

You may have noticed that one idea kept coming back: analysis. It decides which terms exist in the index, and so it decides what can ever match. In episode two, we'll open that up. We'll look at mappings, which tell Elasticsearch what type each field is, and analyzers, which control exactly how text becomes terms.
