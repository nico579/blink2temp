package com.nico.blink2temp.data

import com.nico.blink2temp.blink.CameraInfo
import com.nico.blink2temp.core.Temperature

/** Une mesure ponctuelle enregistrée localement. */
data class Reading(
    val timestamp: Long,
    val cameraName: String,
    val cameraId: String,
    val cameraType: String,
    val model: String,
    val outdoor: Boolean,
    val tempC: Double?,
    val battery: String,
    val batteryLevel: Int?,
    val wifi: Int?,
    val lfr: Int?,
    val status: String,
    val blinkUpdatedAt: String?,
)

/** Statistiques d'une caméra sur une fenêtre temporelle. */
data class CameraStats(
    val count: Int,
    val minC: Double,
    val avgC: Double,
    val maxC: Double,
)

/**
 * Vide la température des relevés qui n'en portent pas une vraie, même règle
 * que `releves` dans storage.py :
 *  - la valeur sort des bornes de vraisemblance ;
 *  - la caméra, hors ligne, n'a rien envoyé depuis le relevé précédent. Blink
 *    répète alors sa dernière température, et les 29 °C d'un après-midi au
 *    soleil se prolongeraient toute la nuit sur la courbe.
 */
fun List<Reading>.clearUnmeasuredTemperatures(): List<Reading> {
    val precedents = HashMap<String, Reading>()
    return sortedBy { it.timestamp }.map { releve ->
        val precedent = precedents.put(releve.cameraName, releve)
        val repete = releve.status == "offline" &&
            releve.blinkUpdatedAt != null &&
            releve.blinkUpdatedAt == precedent?.blinkUpdatedAt
        val mesuree = if (repete) null else Temperature.plausibleOrNull(releve.tempC)
        if (mesuree == releve.tempC) releve else releve.copy(tempC = mesuree)
    }
}

/** Même seuil que SILENCE_MAX_MS dans web.py. */
private const val MAX_SILENCE_MS = 6 * 3_600_000L

/**
 * Découpe une série chronologique aux longs silences. Au-delà de six heures sans
 * mesure, un trait entre les deux bords inventerait des températures.
 */
fun splitAtSilences(points: List<Pair<Long, Double>>): List<List<Pair<Long, Double>>> {
    val segments = mutableListOf<MutableList<Pair<Long, Double>>>()
    for (point in points) {
        val precedent = segments.lastOrNull()?.last()
        if (precedent == null || point.first - precedent.first > MAX_SILENCE_MS) {
            segments.add(mutableListOf(point))
        } else {
            segments.last().add(point)
        }
    }
    return segments
}

fun CameraInfo.toReading(timestamp: Long): Reading = Reading(
    timestamp = timestamp,
    cameraName = name,
    cameraId = id,
    cameraType = type,
    model = model,
    outdoor = outdoor,
    tempC = tempC,
    battery = battery,
    batteryLevel = batteryLevel,
    wifi = wifi,
    lfr = lfr,
    status = status,
    blinkUpdatedAt = updatedAt,
)
