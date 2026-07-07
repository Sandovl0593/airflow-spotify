# Spotify Data Airflow Pipeline

Pipeline de procesamiento en tiempo real sobre el dataset **Spotify Music Analytics (2015–2025)** (+50k registros), con arquitectura multimodelo NoSQL orquestada por Apache Airflow.

---

## Arquitectura

```
stream_generator.py  →  data/queue/ (JSON cada 20s)
                              │
                        Apache Airflow (cada 2 min)
                       ┌──────┼──────┐
                    MongoDB  Cassandra  Neo4j
                       └──────┼──────┘
                          Streamlit Dashboard
```

**Tareas del DAG** (`pipeline_spotify_multimodelo`):
1. `extract_and_validate` — consume JSONs de `data/queue/`, limpia con Pandas, guarda en XCom
2. `load_to_mongodb` — bulk insert en colección `raw_events`
3. `load_to_cassandra` — insert en `streams_by_country_genre` (partición: `country`)
4. `load_to_neo4j` — MERGE de nodos `Artist`, `Track`, `Genre`, `Country` y sus relaciones
5. `clean_up_files` — mueve JSONs de `queue/` a `data/processed/`

---


## Requisitos previos

- Docker Desktop con **mínimo 6 GB RAM** asignada
- Python 3.10+
- 10 GB de espacio en disco libre

## Despliegue

### 1. Dataset
Colocar `spotify_dataset.csv` en `data/raw/`.

### 2. Infraestructura Docker
```bash
cd airflow
docker compose up -d
docker compose ps        # verificar que todos estén Up
```
Servicios: `mongodb:27017`, `cassandra:9042`, `neo4j:7474/7687`, `airflow:8080`

### 3. Productor (terminal separada)
```bash
pip install -r requirements.txt
python producer/stream_generator.py
```

### 4. Airflow
- Abrir `http://localhost:8080` (usuario: `admin`)
- Obtener contraseña:
  ```bash
  docker exec airflow_utec sh -lc 'cat /opt/airflow/standalone_admin_password.txt'
  ```
- Activar el DAG `pipeline_spotify_multimodelo`

### 5. Dashboard
```bash
streamlit run dashboard/app_dashboard.py
# → http://localhost:8501
```

---

## Troubleshooting

| Problema | Solución |
|---|---|
| Contenedores no inician | `docker compose down -v && docker compose up -d` |
| DAG no aparece en Airflow | Verificar sintaxis: `python -m py_compile airflow/dags/dag_streaming_pipeline.py` |
| BDs sin datos | Confirmar que `data/queue/` tiene JSONs; revisar logs de la tarea en Airflow |
| Dashboard sin conexión | Verificar puertos: Mongo `27017`, Cassandra `9042`, Neo4j `7687` |
| Alto uso de recursos | `docker stats`; reducir frecuencia del DAG a `*/5 * * * *` |
