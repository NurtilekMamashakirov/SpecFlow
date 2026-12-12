package dev.specflow.mobile

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException

enum class Place { Login, Home, Repo, Spec, Change, Version, Members, Inbox, Audit }

data class Page(val place: Place, val rid: Int = 0, val sid: Int = 0, val number: Int = 0) {
    val repoPath get() = "/repos/$rid"
    val specPath get() = "$repoPath/specs/$sid"
    val changePath get() = "$specPath/changes/$number"
}

data class Screen(
    val repo: JSONObject = JSONObject(), val spec: JSONObject = JSONObject(),
    val item: JSONObject = JSONObject(), val items: List<JSONObject> = emptyList(),
    val members: List<JSONObject> = emptyList(), val unread: Int = 0
)

class WorkspaceModel(app: Application) : AndroidViewModel(app) {
    private val api = Api()
    private val stack = mutableListOf<Page>()
    var page by mutableStateOf(Page(Place.Login)); private set
    var screen by mutableStateOf(Screen()); private set
    var busy by mutableStateOf(false); private set
    var error by mutableStateOf(""); private set
    var ready by mutableStateOf(true); private set
    var userId by mutableStateOf(0); private set
    var login by mutableStateOf(""); private set
    var message by mutableStateOf(""); private set
    var comparison by mutableStateOf<JSONObject?>(null); private set

    private suspend fun snapshot(p: Page) = withContext(Dispatchers.IO) {
        val inbox = api.item("/notifications")
        val repo = if (p.rid > 0) api.item(p.repoPath) else JSONObject()
        val spec = if (p.sid > 0) api.item(p.specPath) else JSONObject()
        val item = when (p.place) {
            Place.Change -> api.item(p.changePath)
            Place.Version -> api.item("${p.specPath}/versions/${p.number}")
            else -> JSONObject()
        }
        val items = when (p.place) {
            Place.Home -> api.list("/repos")
            Place.Repo -> api.list("${p.repoPath}/specs")
            Place.Audit -> api.list("${p.repoPath}/audit")
            Place.Inbox -> inbox.rows("items")
            else -> emptyList()
        }
        val members = if (p.place in listOf(Place.Members, Place.Change)) api.list("${p.repoPath}/members") else emptyList()
        Screen(repo, spec, item, items, members, inbox.getInt("unread"))
    }

    private fun run(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = ""
        message = ""
        viewModelScope.launch {
            try { block() }
            catch (e: CancellationException) { throw e }
            catch (e: ApiError) {
                if (e.status == 401 && page.place != Place.Login) clear()
                error = e.message.orEmpty()
            }
            catch (e: IOException) { error = "Не удалось связаться с сервером. Проверьте сеть и повторите." }
            catch (e: Exception) { error = e.localizedMessage ?: "Не удалось обработать данные" }
            finally { busy = false }
        }
    }

    private suspend fun show(p: Page, push: Boolean) {
        if (page != p) {
            if (push) stack.add(page)
            screen = Screen()
            comparison = null
            page = p
            ready = false
        }
        screen = snapshot(p)
        ready = true
    }

    fun auth(name: String, password: String, register: Boolean) = run {
        val route = if (register) "register" else "login"
        val u = withContext(Dispatchers.IO) { api.item("/auth/$route", "POST", json("login" to name, "password" to password)) }
        api.token = u.getString("token")
        userId = u.getInt("id")
        login = u.getString("login")
        show(Page(Place.Home), false)
    }

    fun go(p: Page) = run { show(p, true) }
    fun refresh() = run { show(page, false) }
    fun back() = run { if (stack.isNotEmpty()) show(stack.removeAt(stack.lastIndex), false) }
    private fun clear() {
        api.token = ""; userId = 0; login = ""; stack.clear()
        page = Page(Place.Login); screen = Screen(); ready = true; comparison = null
    }
    fun logout() { if (!busy) { clear(); error = ""; message = "" } }

    fun send(path: String, method: String, data: JSONObject? = null,
             destination: (JSONObject) -> Page = { page }) = run {
        val response = withContext(Dispatchers.IO) { api.item(path, method, data) }
        val next = destination(response)
        show(next, next != page)
        message = "Сохранено"
    }

    fun compare(before: Int, after: Int) = run {
        comparison = withContext(Dispatchers.IO) { api.item("${page.specPath}/diff?before=$before&after=$after") }
    }
    fun export(uri: Uri, format: String) = run {
        withContext(Dispatchers.IO) {
            val bytes = api.bytes("${page.specPath}/export?format=$format")
            val resolver = getApplication<Application>().contentResolver
            (resolver.openOutputStream(uri, "wt") ?: throw IOException()).use { it.write(bytes) }
        }
        message = "Файл сохранён"
    }
}
