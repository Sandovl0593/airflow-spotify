from pymongo import MongoClient
from neo4j import GraphDatabase
import subprocess
import sys
import time


# ============================================================
# VALIDACION DE OPERACIONES EN BASES DE DATOS
# ============================================================
# Este script verifica operaciones de escritura, lectura,
# actualizacion y eliminacion sobre las tres bases usadas
# por la arquitectura del proyecto.
#
# Se utiliza un registro controlado de prueba para no modificar
# datos reales del dataset.
# ============================================================


# -----------------------------
# Registro controlado
# -----------------------------

TRACK_ID = "crud_test_001"
TRACK_NAME = "CRUD Test Song"
ARTIST_NAME = "CRUD Test Artist"
GENRE = "Test Genre"
COUNTRY = "Peru"
STREAM_COUNT = 1000
RELEASE_DATE = "2026-07-04"


# -----------------------------
# Conexiones
# -----------------------------

MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB = "spotify_db"
MONGO_COLLECTION = "raw_events"

CASSANDRA_CONTAINER = "cassandra_utec"
CASSANDRA_KEYSPACE = "spotify_analytics"
CASSANDRA_TABLE = "streams_by_country_genre"

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "password123"


# ============================================================
# Funciones generales
# ============================================================

def print_header(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def print_step(action, message):
    print(f"[{action}] {message}")


def run_command(command, timeout=30):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout
    )

    if result.returncode != 0:
        error_message = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(error_message)

    return result.stdout.strip()


def check_docker_container(container_name):
    status = run_command([
        "docker", "inspect",
        "-f", "{{.State.Running}}",
        container_name
    ])

    if status.lower() != "true":
        raise RuntimeError(f"El contenedor {container_name} no esta activo.")


def escape_cql(value):
    return str(value).replace("'", "''")


def run_cql(query, timeout=60):
    """
    Ejecuta sentencias CQL dentro del contenedor de Cassandra.
    Se envia la consulta por STDIN para evitar problemas con consultas multilinea.
    """
    clean_query = query.strip() + "\n"

    result = subprocess.run(
        ["docker", "exec", "-i", CASSANDRA_CONTAINER, "cqlsh"],
        input=clean_query,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout
    )

    if result.returncode != 0:
        error_message = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(error_message)

    output = result.stdout.strip()

    if "SyntaxException" in output or "InvalidRequest" in output or "Traceback" in output:
        raise RuntimeError(output)

    return output


def cassandra_where_clause():
    country = escape_cql(COUNTRY)
    genre = escape_cql(GENRE)
    track_id = escape_cql(TRACK_ID)

    return (
        f"country = '{country}' "
        f"AND genre = '{genre}' "
        f"AND stream_count = {STREAM_COUNT} "
        f"AND track_id = '{track_id}'"
    )


def cleanup_cassandra_record():
    where_clause = cassandra_where_clause()

    run_cql(f"""
USE {CASSANDRA_KEYSPACE};

DELETE FROM {CASSANDRA_TABLE}
WHERE {where_clause};
""")


def cleanup_neo4j_record(session):
    session.run(
        """
        MATCH (t:Track {id: $track_id})
        DETACH DELETE t
        """,
        track_id=TRACK_ID
    )

    session.run(
        """
        MATCH (a:Artist {name: $artist_name})
        DETACH DELETE a
        """,
        artist_name=ARTIST_NAME
    )

    session.run(
        """
        MATCH (g:Genre {name: $genre})
        DETACH DELETE g
        """,
        genre=GENRE
    )


# ============================================================
# Verificacion de conexiones
# ============================================================

def preflight_checks():
    print_header("VERIFICACION DE SERVICIOS")

    run_command(["docker", "--version"])
    print_step("OK", "Docker disponible")

    check_docker_container(CASSANDRA_CONTAINER)
    print_step("OK", f"Cassandra activo en contenedor {CASSANDRA_CONTAINER}")

    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    mongo_client.admin.command("ping")
    mongo_db = mongo_client[MONGO_DB]

    if MONGO_COLLECTION not in mongo_db.list_collection_names():
        mongo_db.create_collection(MONGO_COLLECTION)

    mongo_client.close()
    print_step("OK", f"MongoDB disponible en {MONGO_DB}.{MONGO_COLLECTION}")

    cassandra_check = run_cql(f"""
USE {CASSANDRA_KEYSPACE};

DESCRIBE TABLE {CASSANDRA_TABLE};
""")

    if CASSANDRA_TABLE not in cassandra_check:
        raise RuntimeError("No se encontro la tabla esperada en Cassandra.")

    print_step("OK", f"Cassandra disponible en {CASSANDRA_KEYSPACE}.{CASSANDRA_TABLE}")

    neo4j_driver = GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD)
    )
    neo4j_driver.verify_connectivity()
    neo4j_driver.close()

    print_step("OK", "Neo4j disponible")


# ============================================================
# Operaciones en MongoDB
# ============================================================

def validate_mongodb_operations():
    print_header("MONGODB - raw_events")
    print("Base:", MONGO_DB)
    print("Coleccion:", MONGO_COLLECTION)

    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client[MONGO_DB]
    collection = db[MONGO_COLLECTION]

    try:
        collection.delete_one({"_id": TRACK_ID})

        document = {
            "_id": TRACK_ID,
            "track_id": TRACK_ID,
            "track_name": TRACK_NAME,
            "artist_name": ARTIST_NAME,
            "album_name": "CRUD Test Album",
            "genre": GENRE,
            "release_date": RELEASE_DATE,
            "country": COUNTRY,
            "label": "CRUD Label",
            "popularity": 50,
            "stream_count": STREAM_COUNT,
            "danceability": 0.75,
            "energy": 0.80,
            "tempo": 120.5,
            "source": "crud_demo"
        }

        collection.insert_one(document)
        print_step("CREATE", "Documento creado")

        found = collection.find_one({"_id": TRACK_ID})

        if found is None:
            raise RuntimeError("No se pudo leer el documento creado en MongoDB.")

        print_step("READ", "Documento consultado")
        print({
            "track_id": found.get("track_id"),
            "track_name": found.get("track_name"),
            "artist_name": found.get("artist_name"),
            "genre": found.get("genre"),
            "popularity": found.get("popularity")
        })

        collection.update_one(
            {"_id": TRACK_ID},
            {"$set": {"popularity": 90}}
        )

        updated = collection.find_one({"_id": TRACK_ID})

        if updated is None or updated.get("popularity") != 90:
            raise RuntimeError("No se pudo actualizar el documento en MongoDB.")

        print_step("UPDATE", "Campo popularity actualizado a 90")

        collection.delete_one({"_id": TRACK_ID})
        deleted = collection.find_one({"_id": TRACK_ID})

        if deleted is not None:
            raise RuntimeError("No se pudo eliminar el documento en MongoDB.")

        print_step("DELETE", "Documento eliminado")

    finally:
        collection.delete_one({"_id": TRACK_ID})
        client.close()


# ============================================================
# Operaciones en Cassandra
# ============================================================

def validate_cassandra_operations():
    print_header("CASSANDRA - streams_by_country_genre")
    print("Keyspace:", CASSANDRA_KEYSPACE)
    print("Tabla:", CASSANDRA_TABLE)

    country = escape_cql(COUNTRY)
    genre = escape_cql(GENRE)
    track_id = escape_cql(TRACK_ID)
    track_name = escape_cql(TRACK_NAME)
    artist_name = escape_cql(ARTIST_NAME)
    release_date = escape_cql(RELEASE_DATE)
    where_clause = cassandra_where_clause()

    try:
        cleanup_cassandra_record()

        run_cql(f"""
USE {CASSANDRA_KEYSPACE};

INSERT INTO {CASSANDRA_TABLE}
(
    country,
    genre,
    stream_count,
    track_id,
    track_name,
    artist_name,
    album_name,
    release_date,
    popularity,
    danceability,
    energy,
    tempo,
    label
)
VALUES
(
    '{country}',
    '{genre}',
    {STREAM_COUNT},
    '{track_id}',
    '{track_name}',
    '{artist_name}',
    'CRUD Test Album',
    '{release_date}',
    50,
    0.75,
    0.80,
    120.5,
    'CRUD Label'
);
""")

        print_step("CREATE", "Registro insertado")

        time.sleep(1)

        read_result = run_cql(f"""
USE {CASSANDRA_KEYSPACE};

SELECT country, genre, stream_count, track_id, track_name, artist_name, popularity
FROM {CASSANDRA_TABLE}
WHERE {where_clause};
""")

        if TRACK_ID not in read_result:
            raise RuntimeError("No se pudo consultar el registro en Cassandra.")

        print_step("READ", "Registro consultado")
        print(read_result)

        run_cql(f"""
USE {CASSANDRA_KEYSPACE};

UPDATE {CASSANDRA_TABLE}
SET popularity = 90
WHERE {where_clause};
""")

        time.sleep(1)

        update_result = run_cql(f"""
USE {CASSANDRA_KEYSPACE};

SELECT popularity
FROM {CASSANDRA_TABLE}
WHERE {where_clause};
""")

        if "90" not in update_result:
            raise RuntimeError("No se pudo actualizar el registro en Cassandra.")

        print_step("UPDATE", "Campo popularity actualizado a 90")
        print(update_result)

        run_cql(f"""
USE {CASSANDRA_KEYSPACE};

DELETE FROM {CASSANDRA_TABLE}
WHERE {where_clause};
""")

        time.sleep(1)

        delete_result = run_cql(f"""
USE {CASSANDRA_KEYSPACE};

SELECT track_id
FROM {CASSANDRA_TABLE}
WHERE {where_clause};
""")

        if TRACK_ID in delete_result:
            raise RuntimeError("No se pudo eliminar el registro en Cassandra.")

        print_step("DELETE", "Registro eliminado")

    finally:
        cleanup_cassandra_record()


# ============================================================
# Operaciones en Neo4j
# ============================================================

def validate_neo4j_operations():
    print_header("NEO4J - Artist, Track, Genre")
    print("Relacion: Artist -[:PERFORMS]-> Track -[:BELONGS_TO_GENRE]-> Genre")

    driver = GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USER, NEO4J_PASSWORD)
    )

    try:
        with driver.session() as session:
            cleanup_neo4j_record(session)

            session.run(
                """
                MERGE (a:Artist {name: $artist_name})
                MERGE (g:Genre {name: $genre})
                MERGE (t:Track {id: $track_id})
                SET t.name = $track_name,
                    t.popularity = 50,
                    t.stream_count = $stream_count,
                    t.release_date = $release_date
                MERGE (a)-[:PERFORMS]->(t)
                MERGE (t)-[:BELONGS_TO_GENRE]->(g)
                """,
                artist_name=ARTIST_NAME,
                genre=GENRE,
                track_id=TRACK_ID,
                track_name=TRACK_NAME,
                stream_count=STREAM_COUNT,
                release_date=RELEASE_DATE
            )

            print_step("CREATE", "Nodos y relaciones creados")

            result = session.run(
                """
                MATCH (a:Artist)-[:PERFORMS]->(t:Track)-[:BELONGS_TO_GENRE]->(g:Genre)
                WHERE t.id = $track_id
                RETURN a.name AS artist,
                       t.name AS track,
                       g.name AS genre,
                       t.popularity AS popularity,
                       t.stream_count AS stream_count
                """,
                track_id=TRACK_ID
            ).single()

            if result is None:
                raise RuntimeError("No se pudo consultar la relacion en Neo4j.")

            print_step("READ", "Relacion consultada")
            print({
                "artist": result["artist"],
                "track": result["track"],
                "genre": result["genre"],
                "popularity": result["popularity"],
                "stream_count": result["stream_count"]
            })

            session.run(
                """
                MATCH (t:Track {id: $track_id})
                SET t.popularity = 90
                """,
                track_id=TRACK_ID
            )

            updated = session.run(
                """
                MATCH (t:Track {id: $track_id})
                RETURN t.popularity AS popularity
                """,
                track_id=TRACK_ID
            ).single()

            if updated is None or updated["popularity"] != 90:
                raise RuntimeError("No se pudo actualizar el nodo Track en Neo4j.")

            print_step("UPDATE", "Propiedad popularity actualizada a 90")

            cleanup_neo4j_record(session)

            deleted = session.run(
                """
                MATCH (t:Track {id: $track_id})
                RETURN t
                """,
                track_id=TRACK_ID
            ).single()

            if deleted is not None:
                raise RuntimeError("No se pudo eliminar el nodo Track en Neo4j.")

            print_step("DELETE", "Nodos y relaciones eliminados")

    finally:
        with driver.session() as session:
            cleanup_neo4j_record(session)

        driver.close()


# ============================================================
# Ejecucion general
# ============================================================

def main():
    try:
        print_header("VALIDACION DE OPERACIONES EN BASES DE DATOS")
        print("Registro controlado:", TRACK_ID)

        preflight_checks()

        validate_mongodb_operations()
        validate_cassandra_operations()
        validate_neo4j_operations()

        print_header("RESULTADO FINAL")
        print("MongoDB: operaciones completadas")
        print("Cassandra: operaciones completadas")
        print("Neo4j: operaciones completadas")
        print("Validacion terminada sin errores")

    except Exception as error:
        print_header("EJECUCION DETENIDA")
        print("Detalle:", error)
        print("\nVerificar:")
        print("- Docker Desktop debe estar abierto.")
        print("- Los contenedores deben estar activos.")
        print("- El script debe ejecutarse desde la raiz del proyecto.")
        print("- No debe ejecutarse dentro del modo interactivo >>>.")
        sys.exit(1)


if __name__ == "__main__":
    main()