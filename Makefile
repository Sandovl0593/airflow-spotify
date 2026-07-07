start:
	cd airflow && docker-compose up -d
	cd ..

unpause:
	docker exec airflow_utec airflow dags unpause pipeline_spotify_multimodelo

pause:
	docker exec airflow_utec airflow dags pause pipeline_spotify_multimodelo

validate:
	python scripts/crud_demo.py

stream:
	python producer/stream_generator.py

visualize:
	streamlit run dashboard/app_dashboard.py

stop:
	docker-compose down

clear:
	rm -f data/processed/*.json
	rm -f data/queue/*.json