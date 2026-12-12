package dev.specflow.mobile

data class Actions(val edit: Boolean, val submit: Boolean, val decide: Boolean, val publish: Boolean)

fun allowed(role: String, state: String, author: Boolean, assigned: Boolean, stale: Boolean): Actions {
    val writer = role in setOf("Owner", "Analyst")
    val open = state in setOf("Draft", "Changes Requested")
    return Actions(
        edit = writer && author && (open || stale && state in setOf("Approved", "In Review")),
        submit = writer && author && open && !stale,
        decide = role in setOf("Owner", "Reviewer") && !author && assigned && state == "In Review",
        publish = writer && (author || role == "Owner") && state == "Approved" && !stale
    )
}
