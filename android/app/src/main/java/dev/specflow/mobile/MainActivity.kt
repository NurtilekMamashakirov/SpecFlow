package dev.specflow.mobile

import android.app.Activity
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { Workspace() }
    }
}

@Composable fun Workspace(vm: WorkspaceModel = viewModel()) {
    val systemDark = isSystemInDarkTheme()
    var dark by rememberSaveable { mutableStateOf(systemDark) }
    val view = LocalView.current
    SideEffect {
        val window = (view.context as? Activity)?.window
        if (window != null) {
            val bars = WindowCompat.getInsetsController(window, view)
            bars.isAppearanceLightStatusBars = !dark
            bars.isAppearanceLightNavigationBars = !dark
        }
    }
    MaterialTheme(colorScheme = if (dark) Dark else Light) {
        Surface(Modifier.fillMaxSize()) {
            val p = vm.page
            BackHandler(enabled = p.place !in listOf(Place.Home, Place.Login)) { vm.back() }
            Column(Modifier.safeDrawingPadding().imePadding()) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                    Brand()
                    Row {
                        if (p.place !in listOf(Place.Login, Place.Inbox))
                            TextButton(onClick = { vm.go(Page(Place.Inbox)) }) { Text("Входящие · ${vm.screen.unread}") }
                        TextButton(onClick = { dark = !dark }) { Text(if (dark) "Светлая" else "Тёмная") }
                    }
                }
                HorizontalDivider()
                if (vm.busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                key(p) {
                    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        if (p.place != Place.Login) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            if (p.place == Place.Home) Meta(vm.login) else TextButton(onClick = vm::back) { Text("‹ Назад") }
                            TextButton(onClick = vm::refresh) { Text("Обновить") }
                        }
                        if (vm.error.isNotEmpty()) Text(vm.error, color = MaterialTheme.colorScheme.error)
                        if (vm.message.isNotEmpty()) Meta(vm.message)
                        if (vm.ready) when (p.place) {
                            Place.Login -> Auth(vm)
                            Place.Home -> Home(vm)
                            Place.Repo -> Repo(vm)
                            Place.Spec -> Spec(vm)
                            Place.Version -> Version(vm)
                            Place.Change -> Change(vm)
                            Place.Members -> Members(vm)
                            Place.Inbox -> Inbox(vm)
                            Place.Audit -> {
                                Title("Журнал действий")
                                vm.screen.items.forEach { Meta("${date(it.getString("created"))}  ${it.getString("action")} · ${it.getString("target")} · UID ${it.getInt("user_id")}") }
                            }
                        }
                        Spacer(Modifier.height(16.dp))
                    }
                }
            }
        }
    }
}

@Composable private fun Auth(vm: WorkspaceModel) {
    var register by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    Spacer(Modifier.height(28.dp))
    Title(if (register) "Создать аккаунт" else "Вход в SpecFlow")
    Field(name, "Логин") { name = it }
    OutlinedTextField(password, { password = it }, label = { Text("Пароль") }, singleLine = true,
        visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
    if (register) Meta("Логин от 3 символов (a–z, 0–9, _, ., -). Пароль от 10 символов.")
    Button(onClick = { vm.auth(name, password, register) }, enabled = !vm.busy && name.isNotBlank() && password.isNotEmpty()) {
        Text(if (register) "Зарегистрироваться" else "Войти")
    }
    TextButton(onClick = { register = !register }) { Text(if (register) "Уже есть аккаунт" else "Создать аккаунт") }
}

@Composable fun Home(vm: WorkspaceModel) {
    var query by rememberSaveable { mutableStateOf("") }
    var create by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var description by rememberSaveable { mutableStateOf("") }
    Title("Репозитории")
    Field(query, "Поиск по названию") { query = it }
    val items = vm.screen.items.filter { it.getString("name").contains(query, true) }
    if (items.isEmpty()) Meta(if (query.isEmpty()) "Пока нет репозиториев" else "Совпадений нет")
    items.forEach { repo ->
        Entry(repo.getString("name"), repo.getString("description"), repo.getString("role")) { vm.go(Page(Place.Repo, repo.getInt("id"))) }
    }
    OutlinedButton(onClick = { create = !create }) { Text(if (create) "Свернуть" else "Новый репозиторий") }
    if (create) {
        Field(name, "Название") { name = it }
        Field(description, "Описание") { description = it }
        Button(onClick = { vm.send("/repos", "POST", json("name" to name, "description" to description)) { Page(Place.Repo, it.getInt("id")) } }, enabled = name.isNotBlank() && !vm.busy) { Text("Создать") }
    }
    TextButton(onClick = vm::logout) { Text("Выйти из аккаунта") }
}

@Composable fun Subscribe(vm: WorkspaceModel, scope: Int, active: Boolean) {
    OutlinedButton(onClick = { vm.send("${vm.page.repoPath}/subscription", "PUT", json("scope" to scope, "enabled" to !active)) }) {
        Text(if (active) "Отписаться" else "Подписаться")
    }
}
@Composable fun Repo(vm: WorkspaceModel) {
    val p = vm.page
    val repo = vm.screen.repo
    val role = repo.getString("role")
    var query by rememberSaveable { mutableStateOf("") }
    var adding by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    Meta(role)
    Title(repo.getString("name"))
    if (repo.getString("description").isNotBlank()) Text(repo.getString("description"))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Subscribe(vm, 0, repo.optBoolean("subscribed"))
        TextButton(onClick = { vm.go(p.copy(place = Place.Members)) }) { Text("Участники") }
    }
    Section("Спецификации")
    Field(query, "Поиск спецификации") { query = it }
    val found = vm.screen.items.filter { it.getString("title").contains(query, true) }
    if (found.isEmpty()) Meta("Спецификаций по этому запросу нет")
    found.forEach { spec ->
        val head = spec.getInt("head")
        Entry(spec.getString("title"), if (head == 0) "Ожидает первой публикации" else "Утверждённая версия · v$head") {
            vm.go(p.copy(place = Place.Spec, sid = spec.getInt("id")))
        }
    }
    if (role in listOf("Owner", "Analyst")) {
        OutlinedButton(onClick = { adding = !adding }) { Text("Новая спецификация") }
        if (adding) {
            Field(name, "Название спецификации") { name = it }
            Button(onClick = { vm.send("${p.repoPath}/specs", "POST", json("title" to name)) { p.copy(place = Place.Spec, sid = it.getInt("id")) } }, enabled = name.isNotBlank() && !vm.busy) { Text("Создать") }
        }
    }
    if (role == "Owner") TextButton(onClick = { vm.go(p.copy(place = Place.Audit)) }) { Text("Журнал действий") }
}
