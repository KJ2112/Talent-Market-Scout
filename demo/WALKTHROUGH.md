# Demo walkthrough · 2–3 minutes

**0:00–0:20 · Open the web app**

“This is Talent Market Scout. A customer success manager gives it a hiring request and gets a brief on postings, pay and skills. I’ll use synthetic fixtures so the walkthrough works with placeholder credentials.”

**0:20–0:45 · Run Data Analyst, Bangalore**

“The title and location are already clear. The scout gathers postings and returns a brief. Each insight shows a confidence tag and a supporting count. The JSON export links insights back to posting IDs, and Markdown is the shareable brief.”

**0:45–1:15 · Run Engineer, Texas**

“This request could mean several engineering specialties and a statewide or local market. The scout pauses for two answers. I’ll enter Software Engineer and Austin, Texas. The same thread resumes, logs both answers, and broadens the date range if the initial sample is too thin.”

**1:15–1:55 · Open scout/graph.py and scout/research.py**

“The graph has two important conditional edges. Intake decides if clarification is needed. Fetch decides if we need to widen the search, with at most two retries. In live mode a model chooses calls to the Adzuna tool within the approved plan. The collector deduplicates before measuring the sample and uses LangGraph Send to analyse postings in parallel. Python computes the market statistics from those postings.”

**1:55–2:20 · Show the second brief’s run notes**

“The run notes show exactly what was asked, what changed in the search, and how many postings were available. The outlook uses employer demand because the data has no supply signal. I’d calibrate it with labeled searches and candidate-supply data before using it to predict time-to-hire.”
