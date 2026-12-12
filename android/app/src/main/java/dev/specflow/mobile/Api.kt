package dev.specflow.mobile

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

class ApiError(val status: Int, message: String) : IOException(message)

fun json(vararg pairs: Pair<String, Any?>) = JSONObject().apply {
    pairs.forEach { (key, value) -> put(key, value ?: JSONObject.NULL) }
}

fun JSONArray.rows() = (0 until length()).map { getJSONObject(it) }
fun JSONObject.rows(key: String) = optJSONArray(key)?.rows().orEmpty()

class Api(private val origin: String = BuildConfig.API_URL) {
    @Volatile var token = ""
    fun bytes(path: String, method: String = "GET", data: JSONObject? = null): ByteArray {
        val connection = URL(origin + path).openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 8000
            connection.readTimeout = 20000
            connection.instanceFollowRedirects = false
            connection.requestMethod = method
            if (token.isNotEmpty()) connection.setRequestProperty("Authorization", "Bearer $token")
            if (data != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(data.toString().toByteArray()) }
            }
            val status = connection.responseCode
            if (status !in 200..299) {
                val raw = connection.errorStream?.bufferedReader()?.use { it.readText() }.orEmpty()
                val detail = runCatching { JSONObject(raw).opt("detail") as? String }.getOrNull()
                throw ApiError(status, detail ?: if (status == 422) "Проверьте заполненные поля" else "Ошибка сервера ($status)")
            }
            return connection.inputStream.use { it.readBytes() }
        } finally { connection.disconnect() }
    }

    fun item(path: String, method: String = "GET", data: JSONObject? = null) =
        JSONObject(bytes(path, method, data).toString(Charsets.UTF_8))
    fun list(path: String) = JSONArray(bytes(path).toString(Charsets.UTF_8)).rows()
}
