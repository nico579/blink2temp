"""Gestion de la base de données SQLite pour l'historique des températures.

Conserve chaque relevé horodaté par caméra, permet l'analyse statistique
(min/max/moyenne) et l'exportation CSV.
"""

from __future__ import annotations

from contextlib import contextmanager
import csv
import datetime as dt
import math
from pathlib import Path
import sqlite3
from typing import Any, Generator

import paths

DB_FILENAME = "temperatures.db"

CHAMPS = (
    "recorded_at", "local_time", "camera_name", "camera_id", "camera_type",
    "model", "is_outdoor", "temp_c", "temp_f", "battery", "battery_level",
    "wifi_strength", "lfr_signal", "status", "blink_updated_at",
)

# Hors de cette plage, ce n'est plus une mesure mais un défaut du capteur : une
# caméra qui redémarre (changement de piles) publie par exemple -98 °F. Les
# bornes sont larges à dessein, car un boîtier en plein soleil dépasse
# réellement 40 °C, et une hausse de 20 °C en une heure n'est pas une erreur.
TEMP_MIN_PLAUSIBLE_C = -40.0
TEMP_MAX_PLAUSIBLE_C = 70.0

# La table ``readings`` garde tout ce que Blink renvoie. Les lectures passent
# par ``releves`` : les mêmes lignes, où temp_c est vide si rien n'a été mesuré,
#  - parce que la valeur sort des bornes ci-dessus ;
#  - parce qu'une caméra hors ligne n'a rien envoyé depuis le relevé précédent.
#    Blink répète alors sa dernière température, et les 29 °C d'un après-midi
#    au soleil se prolongeaient toute la nuit sur la courbe.
# Le relevé précédent n'est cherché, dans l'index, que pour une caméra hors ligne :
# une fonction de fenêtre (LAG) relirait toute la table à chaque requête.
_TEMP_MESUREE = f"""
    CASE WHEN temp_c BETWEEN {TEMP_MIN_PLAUSIBLE_C} AND {TEMP_MAX_PLAUSIBLE_C}
          AND (status IS NOT 'offline' OR blink_updated_at IS NULL OR blink_updated_at IS NOT (
              SELECT precedent.blink_updated_at FROM readings AS precedent
              WHERE precedent.camera_name = readings.camera_name
                AND precedent.recorded_at < readings.recorded_at
              ORDER BY precedent.recorded_at DESC LIMIT 1
          ))
         THEN temp_c END AS temp_c"""
_COLONNES = ", ".join(_TEMP_MESUREE if champ == "temp_c" else champ for champ in CHAMPS)
RELEVES = f"WITH releves AS (SELECT id, {_COLONNES} FROM readings)"


def temperature_plausible(temp_c: float | None) -> bool:
    """Vrai si la valeur est une température que la caméra a pu réellement mesurer."""
    return (
        temp_c is not None
        and math.isfinite(temp_c)
        and TEMP_MIN_PLAUSIBLE_C <= temp_c <= TEMP_MAX_PLAUSIBLE_C
    )


class Storage:
    def __init__(self, db_path: Path | str | None = None):
        if db_path is None:
            self.db_path = paths.dossier_donnees() / DB_FILENAME
        else:
            self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Ouvre une connexion SQLite, gère le commit et garantit la fermeture du handle."""
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        """Crée les tables et index nécessaires si absents."""
        with self._connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at TEXT NOT NULL,
                    local_time TEXT NOT NULL,
                    camera_name TEXT NOT NULL,
                    camera_id TEXT,
                    camera_type TEXT,
                    model TEXT,
                    is_outdoor INTEGER NOT NULL DEFAULT 1,
                    temp_c REAL,
                    temp_f REAL,
                    battery TEXT,
                    battery_level INTEGER,
                    wifi_strength INTEGER,
                    lfr_signal INTEGER,
                    status TEXT,
                    blink_updated_at TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_readings_camera_time 
                ON readings (camera_name, recorded_at)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_readings_recorded_at 
                ON readings (recorded_at)
            """)

    def enregistrer_releves(self, releves: list[dict[str, Any]]) -> int:
        """Enregistre un lot de relevés de caméras dans la base."""
        if not releves:
            return 0
        insert_query = f"""
            INSERT INTO readings ({", ".join(CHAMPS)})
            VALUES ({", ".join(f":{champ}" for champ in CHAMPS)})
        """
        normalises = [
            {c: r.get(c, 1 if c == "is_outdoor" else None) for c in CHAMPS}
            for r in releves
        ]
        with self._connection() as conn:
            conn.executemany(insert_query, normalises)
        return len(releves)

    def obtenir_dernieres_temperatures(self, outdoor_only: bool = True) -> list[dict[str, Any]]:
        """Renvoie l'état le plus récent de chaque caméra et sa dernière vraie mesure.

        Les deux ne datent pas toujours du même relevé : une caméra hors ligne
        depuis hier garde sa température d'hier. ``temp_local_time`` dit quand
        cette température a été relevée.
        """
        condition = "is_outdoor = 1" if outdoor_only else "1 = 1"
        derniers: list[dict[str, Any]] = []
        with self._connection() as conn:
            noms = conn.execute(
                "SELECT DISTINCT camera_name FROM readings ORDER BY camera_name"
            ).fetchall()
            for (nom,) in noms:
                releve = self._dernier_releve(conn, nom, condition)
                if releve is None:  # caméra écartée par le filtre
                    continue
                mesure = self._dernier_releve(conn, nom, f"{condition} AND temp_c IS NOT NULL") or {}
                releve["temp_c"] = mesure.get("temp_c")
                releve["temp_f"] = mesure.get("temp_f")
                releve["temp_local_time"] = mesure.get("local_time")
                derniers.append(releve)
        return derniers

    @staticmethod
    def _dernier_releve(conn: sqlite3.Connection, camera: str, condition: str) -> dict[str, Any] | None:
        row = conn.execute(f"""
            {RELEVES}
            SELECT * FROM releves WHERE camera_name = ? AND {condition}
            ORDER BY recorded_at DESC LIMIT 1
        """, (camera,)).fetchone()
        return dict(row) if row else None

    def obtenir_historique(
        self,
        camera: str | None = None,
        heures: int | None = 24,
        debut: str | None = None,
        fin: str | None = None,
        outdoor_only: bool = True,
        limite: int = 20000,
    ) -> list[dict[str, Any]]:
        """Renvoie les relevés sur la période demandée, du plus ancien au plus récent.

        Au-delà de ``limite``, ce sont les relevés les plus récents qui restent.
        """
        conditions: list[str] = []
        params: list[Any] = []

        if debut:
            conditions.append("recorded_at >= ?")
            params.append(debut)
        elif heures is not None and heures > 0:
            since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=heures)).isoformat()
            conditions.append("recorded_at >= ?")
            params.append(since)

        if fin:
            conditions.append("recorded_at <= ?")
            params.append(fin)

        if outdoor_only:
            conditions.append("is_outdoor = 1")
        if camera:
            conditions.append("camera_name = ?")
            params.append(camera)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"""
            {RELEVES}
            SELECT * FROM releves
            {where_clause}
            ORDER BY recorded_at DESC, id DESC
            LIMIT ?
        """
        params.append(limite)
        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in reversed(rows)]

    def obtenir_statistiques(
        self,
        heures: int = 24,
        outdoor_only: bool = True,
    ) -> list[dict[str, Any]]:
        """Calcule min, max, moyenne sur la période pour chaque caméra."""
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=heures)).isoformat()
        filtre = "AND is_outdoor = 1" if outdoor_only else ""
        query = f"""
            {RELEVES}
            SELECT 
                camera_name,
                model,
                MIN(temp_c) as min_temp_c,
                MAX(temp_c) as max_temp_c,
                ROUND(AVG(temp_c), 1) as avg_temp_c,
                COUNT(temp_c) as count,
                MAX(recorded_at) as last_seen
            FROM releves
            WHERE recorded_at >= ? AND temp_c IS NOT NULL {filtre}
            GROUP BY camera_name
            ORDER BY camera_name ASC
        """
        with self._connection() as conn:
            rows = conn.execute(query, (since,)).fetchall()
            return [dict(r) for r in rows]

    def exporter_csv(self, chemin: Path | str, heures: int | None = None) -> int:
        """Exporte l'historique des relevés dans un fichier CSV."""
        chemin = Path(chemin)
        chemin.parent.mkdir(parents=True, exist_ok=True)

        query = f"{RELEVES} SELECT * FROM releves"
        params: list[Any] = []
        if heures is not None:
            since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=heures)).isoformat()
            query += " WHERE recorded_at >= ?"
            params.append(since)
        query += " ORDER BY recorded_at DESC, id DESC"

        with self._connection() as conn:
            cursor = conn.execute(query, params)
            colonnes = [desc[0] for desc in cursor.description]
            lignes = cursor.fetchall()

        with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(colonnes)
            for row in lignes:
                writer.writerow(list(row))

        return len(lignes)

    def reinitialiser_base(self) -> int:
        """Supprime tous les relevés de la base de données et optimise l'espace."""
        with self._connection() as conn:
            supprimes = conn.execute("DELETE FROM readings").rowcount
            # SQLite refuse VACUUM tant que la transaction du DELETE est ouverte.
            conn.commit()
            conn.execute("VACUUM")
            return supprimes
