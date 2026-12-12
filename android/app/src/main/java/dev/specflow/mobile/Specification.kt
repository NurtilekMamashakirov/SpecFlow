package dev.specflow.mobile

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable fun Editor(initial: String, initialReason: String, busy: Boolean, save: (String, String) -> Unit) {
    var body by rememberSaveable { mutableStateOf(initial) }
    var reason by rememberSaveable { mutableStateOf(initialReason) }
    var preview by rememberSaveable { mutableStateOf(false) }
    Field(reason, "Причина изменения") { reason = it }
    TextButton(onClick = { preview = !preview }) { Text(if (preview) "Редактировать Markdown" else "Предпросмотр") }
    if (preview) Markdown(body) else Field(body, "Markdown", 6) { body = it }
    Button(onClick = { save(body, reason) }, enabled = !busy && body.isNotBlank() && reason.isNotBlank()) { Text("Сохранить черновик") }
}

@Composable fun Spec(vm: WorkspaceModel) {
    val p = vm.page
    val s = vm.screen.spec
    val head = s.getInt("head")
    val role = vm.screen.repo.getString("role")
    val tabs = if (role == "Developer") listOf("Текст", "История") else listOf("Текст", "Ревью", "История")
    var tab by rememberSaveable { mutableStateOf("Текст") }
    var editing by rememberSaveable { mutableStateOf(false) }
    Meta(vm.screen.repo.optString("name") + if (head == 0) " / Черновик" else " / v$head")
    Title(s.getString("title"))
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        tabs.forEach { FilterChip(selected = tab == it, onClick = { tab = it }, label = { Text(it) }) }
    }
    when (tab) {
        "Текст" -> {
            if (head > 0) Markdown(s.getString("body")) else Meta("Пока нет опубликованных версий")
            Subscribe(vm, p.sid, s.getBoolean("subscribed"))
            if (head > 0) Export(vm)
        }
        "Ревью" -> {
            val changes = s.rows("changes")
            if (changes.isEmpty()) Meta("Запросов пока нет")
            changes.forEach {
                Entry(it.getString("reason"), it.getString("author"), "CR-${it.getInt("id")} / ${stateLabel(it.getString("state"))}") {
                    vm.go(p.copy(place = Place.Change, number = it.getInt("id")))
                }
            }
            if (role in listOf("Owner", "Analyst")) {
                OutlinedButton(onClick = { editing = !editing }) { Text(if (editing) "Закрыть редактор" else "Новый запрос") }
                if (editing) {
                    val initialBase = rememberSaveable { head }
                    Editor(s.getString("body"), "", vm.busy) { body, reason ->
                        vm.send("${p.specPath}/changes", "POST", json("base" to initialBase, "body" to body, "reason" to reason)) {
                            p.copy(place = Place.Change, number = it.getInt("id"))
                        }
                    }
                }
            }
        }
        "История" -> {
            val versions = s.rows("versions")
            if (versions.isEmpty()) Meta("История появится после публикации")
            versions.forEach { v ->
                Entry(v.getString("reason"), "${v.getString("author")} · ${date(v.getString("created"))}", "v${v.getInt("number")}") {
                    vm.go(p.copy(place = Place.Version, number = v.getInt("number")))
                }
            }
            if (versions.size > 1) {
                val nums = versions.map { it.getInt("number").toString() }
                var before by rememberSaveable { mutableStateOf(nums[1]) }
                var after by rememberSaveable { mutableStateOf(nums[0]) }
                Section("Сравнение версий")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Pick("Из", before, nums) { before = it }
                    Pick("В", after, nums) { after = it }
                }
                Button(onClick = { vm.compare(before.toInt(), after.toInt()) }) { Text("Сравнить") }
                vm.comparison?.let { DiffTable(it) }
            }
        }
    }
}

@Composable private fun Export(vm: WorkspaceModel) {
    val formats = mapOf("Markdown" to "markdown", "JSON" to "json", "Пакет для AI" to "zip")
    var choice by rememberSaveable { mutableStateOf("Markdown") }
    val format = formats.getValue(choice)
    val mime = mapOf("markdown" to "text/markdown", "json" to "application/json", "zip" to "application/zip").getValue(format)
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(mime)) { uri ->
        if (uri != null) vm.export(uri, format)
    }
    Section("Экспорт контекста")
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Pick("Формат", choice, formats.keys.toList()) { choice = it }
        Button(onClick = { launcher.launch("spec-${vm.page.sid}-v${vm.screen.spec.optInt("head")}.${if (format == "markdown") "md" else format}") }) { Text("Сохранить") }
    }
}

@Composable fun Version(vm: WorkspaceModel) {
    val v = vm.screen.item
    val p = vm.page
    Meta("v${p.number} / ${date(v.getString("created"))} / ${v.getString("author")}")
    Title(vm.screen.spec.getString("title"))
    Section(v.getString("reason"))
    Markdown(v.getString("body"))
    if (vm.screen.repo.optString("role") in listOf("Owner", "Analyst"))
        Button(onClick = { vm.send("${p.specPath}/versions/${p.number}/restore", "POST") {
            p.copy(place = Place.Change, number = it.getInt("id"))
        } }) { Text("Восстановить через ревью") }
}

@Composable fun Change(vm: WorkspaceModel) {
    val c = vm.screen.item
    val p = vm.page
    val state = c.getString("state")
    val rev = c.getInt("revision")
    val head = vm.screen.spec.getInt("head")
    val stale = c.getInt("base") != head
    val role = vm.screen.repo.getString("role")
    val author = c.getInt("author_id")
    val actions = allowed(role, state, vm.userId == author, vm.userId == c.optInt("reviewer_id"), stale)
    var editing by rememberSaveable(rev) { mutableStateOf(false) }
    fun act(name: String, reviewer: Int? = null) = vm.send("${p.changePath}/actions", "POST",
        json("action" to name, "revision" to rev, "reviewer_id" to reviewer))
    Meta("CR-${p.number} / ${stateLabel(state)}")
    Title(c.getString("reason"))
    Meta("${c.getString("author")} · база v${c.getInt("base")} · ${date(c.getString("created"))}")
    val assigned = vm.screen.members.find { it.getInt("id") == c.optInt("reviewer_id") }
    if (assigned != null) Meta("Ревьюер · ${assigned.getString("login")}")
    if (stale && state !in listOf("Merged", "Rejected")) {
        Text("База изменилась до v$head. Сверьте новый текст с опубликованным и повторите согласование.", color = MaterialTheme.colorScheme.error)
        if (actions.edit) { Section("Актуальная версия · v$head"); Markdown(vm.screen.spec.getString("body")) }
    }
    if (actions.edit) {
        OutlinedButton(onClick = { editing = !editing }) { Text(if (editing) "Закрыть редактор" else if (stale) "Перенести на v$head" else "Изменить черновик") }
        if (editing) Editor(c.getString("body"), c.getString("reason"), vm.busy) { body, reason ->
            vm.send(p.changePath, "PUT", json("revision" to rev, "base" to head, "body" to body, "reason" to reason))
        }
    }
    if (actions.submit && !editing) {
        val reviewers = vm.screen.members.filter { it.getInt("id") != author && it.getString("role") in listOf("Reviewer", "Owner") }
        val names = reviewers.map { it.getString("login") }
        val previous = assigned?.optString("login")?.takeIf { it in names }
        var selected by rememberSaveable(names, previous) { mutableStateOf(previous ?: names.firstOrNull().orEmpty()) }
        Pick("Ревьюер", selected, names) { selected = it }
        if (names.isEmpty()) Meta("Добавьте в репозиторий второго участника с ролью Reviewer или Owner")
        Button(onClick = { act("submit", reviewers.first { it.getString("login") == selected }.getInt("id")) },
            enabled = selected in names && !vm.busy) { Text("Отправить на ревью") }
    }
    if (actions.decide) {
        Button(onClick = { act("approve") }) { Text("Утвердить") }
        Row { TextButton(onClick = { act("request_changes") }) { Text("На доработку") }
              TextButton(onClick = { act("reject") }) { Text("Отклонить") } }
    }
    if (actions.publish) Button(onClick = { act("merge") }) { Text("Опубликовать версию") }
    Section("Изменения")
    DiffTable(c.getJSONObject("diff"))
    val reviews = c.rows("reviews")
    if (reviews.isNotEmpty()) Section("Решения")
    reviews.forEach { Meta("${it.getString("reviewer")} · ${stateLabel(it.getString("decision"))} · ${date(it.getString("created"))}") }
    Section("Обсуждение")
    val comments = c.rows("comments")
    if (comments.isEmpty()) Meta("Комментариев пока нет")
    comments.forEach { Meta("${it.getString("author")} · ${date(it.getString("created"))}"); Text(it.getString("body")) }
    var comment by rememberSaveable(comments.size) { mutableStateOf("") }
    Field(comment, "Комментарий") { comment = it }
    OutlinedButton(onClick = { vm.send("${p.changePath}/comments", "POST", json("body" to comment)) }, enabled = comment.isNotBlank() && !vm.busy) { Text("Добавить комментарий") }
}
