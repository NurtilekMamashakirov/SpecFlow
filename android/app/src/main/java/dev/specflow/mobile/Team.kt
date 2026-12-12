package dev.specflow.mobile

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable

@Composable fun Members(vm: WorkspaceModel) {
    val path = vm.page.repoPath + "/members"
    val owner = vm.screen.repo.getString("role") == "Owner"
    var login by rememberSaveable { mutableStateOf("") }
    var role by rememberSaveable { mutableStateOf("Analyst") }
    var removing by remember { mutableStateOf(0) }
    Title("Участники")
    vm.screen.members.forEach { member ->
        val name = member.getString("login")
        if (owner) {
            Entry(name, member.getString("role")) { login = name; role = member.getString("role") }
        } else { Text(name); Meta(member.getString("role")) }
    }
    if (owner) {
        Section("Управление доступом")
        Field(login, "Логин участника") { login = it }
        Pick("Роль", role, listOf("Owner", "Analyst", "Reviewer", "Developer")) { role = it }
        Button(onClick = { vm.send(path, "PUT", json("login" to login, "role" to role)) },
            enabled = login.isNotBlank() && !vm.busy) { Text("Назначить роль") }
        val selected = vm.screen.members.firstOrNull { it.getString("login") == login }
        if (selected != null) TextButton(onClick = { removing = selected.getInt("id") }) { Text("Удалить участника") }
        if (removing != 0) AlertDialog(onDismissRequest = { removing = 0 }, title = { Text("Удалить $login?") },
            text = { Text("Участник потеряет доступ к репозиторию.") },
            confirmButton = { TextButton(onClick = { vm.send("$path/$removing", "DELETE"); removing = 0 }) { Text("Удалить") } },
            dismissButton = { TextButton(onClick = { removing = 0 }) { Text("Отмена") } })
    }
}

@Composable fun Inbox(vm: WorkspaceModel) {
    val labels = mapOf("reviewer_removed" to "Выберите нового ревьюера", "assigned" to "Вам назначено ревью", "review_created" to "Новый запрос на ревью",
        "approved" to "Изменения утверждены", "rejected" to "Запрос отклонён", "comment" to "Новый комментарий",
        "changes_requested" to "Запрошены доработки", "published" to "Новая публикация")
    Title("Входящие")
    Meta("Непрочитанных · ${vm.screen.unread}")
    if (vm.screen.items.isEmpty()) Text("Здесь появятся события по вашим подпискам и запросам.")
    vm.screen.items.forEach { n ->
        val cid = n.optInt("change_id")
        Entry(labels[n.getString("kind")].orEmpty(), "Спецификация #${n.getInt("spec_id")} · ${date(n.getString("created"))}",
            if (n.getBoolean("seen")) "Прочитано" else "Новое") {
            vm.send("/notifications/${n.getInt("id")}/read", "POST") {
                Page(if (cid > 0) Place.Change else Place.Spec, n.getInt("repo_id"), n.getInt("spec_id"), cid)
            }
        }
    }
}
