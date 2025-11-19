import os
import streamlit as st

from openai_client import extract_criteria
from ao3_scraper import search_works

try:
	import embeddings
except Exception:
	embeddings = None

st.set_page_config(page_title="AO3 Recommender", layout="wide")

st.title("Recomendador de fanfics (AO3)")

st.markdown("Digite o que você quer — por exemplo: 'Quero uma fanfic com o ship X, enemies to lovers, angst e final feliz'")

# Minimal ChatGPT-like centering + styles
st.markdown(
	"""
	<style>
	.chat-container {display:flex; justify-content:center;}
	.chat-box {width:100%; max-width:760px; margin:0 auto;}
	.result-card {padding:12px; border-radius:8px; background:#ffffff; box-shadow:0 1px 3px rgba(0,0,0,0.08); margin-bottom:12px}
	</style>
	""",
	unsafe_allow_html=True,
)

col_l, col_c, col_r = st.columns([1, 3, 1])
with col_c:
	st.markdown('<div class="chat-box">', unsafe_allow_html=True)
	user_prompt = st.text_area("O que você procura?", height=90, key="prompt", placeholder="Ex: Quero uma fanfic com o ship X, enemies to lovers, angst e final feliz")
	cols = st.columns([3,1])
	with cols[0]:
		max_results = st.slider("Máx. resultados", 1, 20, 8)
	with cols[1]:
		search_button = st.button("Buscar")
	st.markdown('</div>', unsafe_allow_html=True)

if search_button and user_prompt.strip():
	with st.spinner("Interpretando critérios com OpenAI..."):
		try:
			criteria = extract_criteria(user_prompt)
		except Exception as e:
			st.error(f"Erro ao chamar OpenAI: {e}")
			st.stop()

	st.subheader("Buscando no AO3 — analisando sumários e tags")
	with st.spinner("Raspando AO3 (pode demorar alguns segundos)..."):
		try:
			# fetch a few more results to have room for semantic re-ranking
			raw_results = search_works(criteria, max_results=max_results * 3)
		except Exception as e:
			st.error(f"Erro ao raspar AO3: {e}")
			st.stop()

	if not raw_results:
		st.info("Nenhuma fanfic encontrada com os critérios fornecidos.")
	else:
		# Attempt to index and semantic-rank using ChromaDB if available
		ranked = None
		if embeddings is not None:
			try:
				with st.spinner("Indexando e rodando busca semântica (ChromaDB)..."):
					embeddings.upsert_works(raw_results)
					# Build a compact query from criteria
					parts = []
					if criteria.get("ship"):
						parts.append(criteria.get("ship"))
					parts.extend(criteria.get("tags") or [])
					parts.extend(criteria.get("extra") or [])
					query_text = " ".join(parts).strip() or user_prompt
					sem = embeddings.semantic_search(query_text, n_results=max_results)

					# Map search ids (urls) back to raw results
					by_id = {r.get("url") or f"work:{i}": r for i, r in enumerate(raw_results)}
					ordered = []
					for s in sem:
						wid = s.get("id")
						item = by_id.get(wid)
						if item:
							item = dict(item)
							item["_score"] = s.get("score")
							ordered.append(item)

					# Append any raw results not in embeddings results (fallback)
					seen = set([it.get("url") for it in ordered])
					for r in raw_results:
						if r.get("url") not in seen:
							ordered.append(r)

					ranked = ordered[:max_results]
			except Exception as e:
				st.warning(f"Embeddings/ChromaDB indisponível ou falhou: {e}. Mostrando resultados rasteiros.")
				ranked = raw_results[:max_results]
		else:
			ranked = raw_results[:max_results]

		# show results centered and styled
		with col_c:
			for i, r in enumerate(ranked, 1):
				title = r.get('title') or '(sem título)'
				url = r.get('url') or ''
				author = r.get('author') or 'desconhecido'
				score = r.get('_score')
				st.markdown(f"<div class='result-card'><b>{i}. <a href='{url}' target='_blank'>{title}</a></b> — por {author}", unsafe_allow_html=True)
				summary = r.get("summary","")
				if summary:
					st.markdown(f"<div style='margin-top:8px'>{summary}</div>", unsafe_allow_html=True)
				tags = r.get("tags") or []
				if tags:
					st.markdown(f"<div style='margin-top:6px;color:#666'>Tags: {', '.join(tags[:12])}</div>", unsafe_allow_html=True)
				if score is not None:
					st.markdown(f"<div style='margin-top:6px;color:#666'>Compatibilidade (distância): {score:.4f}</div>", unsafe_allow_html=True)
				st.markdown("</div>", unsafe_allow_html=True)

else:
	st.info("Escreva sua busca acima e pressione Buscar.")

