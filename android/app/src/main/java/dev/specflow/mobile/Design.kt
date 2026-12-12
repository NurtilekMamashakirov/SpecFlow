package dev.specflow.mobile

import android.util.TypedValue
import android.widget.TextView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import io.noties.markwon.Markwon
import org.json.JSONObject

val Ink = Color(0xff123c37)
private val paper = Color(0xfff6f7f1)
val Light = lightColorScheme(
    primary = Color(0xff116b59), onPrimary = Color.White, background = paper, surface = paper,
    surfaceContainer = Color(0xffe9ede5), surfaceContainerLow = Color(0xffeff2eb),
    onSurface = Color(0xff182b26), secondary = Color(0xff586956), secondaryContainer = Color(0xffcde8d7),
    outlineVariant = Color(0xffc9d2c7), primaryContainer = Color(0xffc1ecd7)
)
val Dark = darkColorScheme(
    primary = Color(0xff8dd9b9), background = Color(0xff11211e), surface = Color(0xff11211e),
    surfaceContainer = Color(0xff21342f), surfaceContainerLow = Color(0xff1b2d28),
    onSurface = Color(0xffe0eee5), primaryContainer = Color(0xff204f42), secondaryContainer = Color(0xff2d5545)
)

@Composable fun Brand() {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Canvas(Modifier.size(32.dp).clip(RoundedCornerShape(9.dp)).background(Ink)) {
            for (i in 0..2) {
                val y = size.height * (.32f + i * .17f)
                drawLine(Color(0xffa9e4ba), Offset(size.width * .24f, y + size.height * .08f),
                    Offset(size.width * .76f, y - size.height * .08f), size.width * .08f)
            }
        }
        Text("SpecFlow", fontSize = 21.sp, fontWeight = FontWeight.Bold, letterSpacing = (-.8).sp)
    }
}

@Composable fun Title(text: String) {
    Text(text, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold, letterSpacing = (-1).sp)
}
@Composable fun Section(text: String) {
    Text(text, modifier = Modifier.padding(top = 10.dp), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
}
@Composable fun Meta(text: String) {
    Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, fontFamily = FontFamily.Monospace)
}
@Composable fun Entry(title: String, detail: String, tag: String = "", click: () -> Unit) {
    Surface(shape = RoundedCornerShape(14.dp), color = MaterialTheme.colorScheme.surfaceContainerLow,
        modifier = Modifier.fillMaxWidth().clickable(onClick = click)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            if (tag.isNotEmpty()) Meta(tag)
            Text(title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            if (detail.isNotBlank()) Text(detail, style = MaterialTheme.typography.bodyMedium)
        }
    }
}
@Composable fun Field(text: String, label: String, lines: Int = 1, onChange: (String) -> Unit) {
    OutlinedTextField(value = text, onValueChange = onChange, label = { Text(label) }, modifier = Modifier.fillMaxWidth(),
        minLines = lines, singleLine = lines == 1, shape = RoundedCornerShape(12.dp))
}
@Composable fun Pick(label: String, value: String, options: List<String>, select: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { open = true }, enabled = options.isNotEmpty()) { Text("$label · $value ▾") }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { DropdownMenuItem(text = { Text(it) }, onClick = { select(it); open = false }) }
        }
    }
}
@Composable fun Markdown(source: String) {
    val color = MaterialTheme.colorScheme.onSurface.toArgb()
    AndroidView(modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp), factory = { ctx ->
        TextView(ctx).apply {
            tag = Markwon.create(ctx)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextIsSelectable(true)
            setLineSpacing(3f, 1.1f)
        }
    }, update = { view -> view.setTextColor(color); (view.tag as Markwon).setMarkdown(view, source) })
}
@Composable fun DiffTable(diff: JSONObject) {
    val dark = MaterialTheme.colorScheme.background == Dark.background
    Meta("+${diff.optInt("added")}   −${diff.optInt("removed")} строк")
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp))) {
        val lines = diff.rows("lines")
        var chunk by remember(diff) { mutableIntStateOf(0) }
        if (lines.size > 100) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { chunk-- }, enabled = chunk > 0) { Text("Назад") }
                Meta("${chunk * 100 + 1}–${minOf((chunk + 1) * 100, lines.size)} / ${lines.size}")
                TextButton(onClick = { chunk++ }, enabled = (chunk + 1) * 100 < lines.size) { Text("Далее") }
            }
        }
        lines.drop(chunk * 100).take(100).forEach { line ->
            val kind = line.optString("kind")
            val bg = when (kind) {
                "add" -> if (dark) Color(0xff214c37) else Color(0xffdcf3dc)
                "delete" -> if (dark) Color(0xff5a3233) else Color(0xffffe1df)
                else -> MaterialTheme.colorScheme.surfaceContainer
            }
            val old = if (line.isNull("old")) "·" else line.getInt("old").toString()
            val new = if (line.isNull("new")) "·" else line.getInt("new").toString()
            Row(Modifier.fillMaxWidth().background(bg).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Text("$old  $new", Modifier.widthIn(min = 48.dp), fontFamily = FontFamily.Monospace, fontSize = 11.sp)
                Text(line.optString("text"), fontFamily = FontFamily.Monospace, fontSize = 13.sp, lineHeight = 18.sp)
            }
        }
    }
}

fun date(value: String) = runCatching {
    java.time.Instant.parse(value).atZone(java.time.ZoneId.systemDefault())
        .format(java.time.format.DateTimeFormatter.ofPattern("dd.MM.yy HH:mm"))
}.getOrDefault(value)
fun stateLabel(state: String) = when (state) {
    "Draft" -> "Черновик"; "In Review" -> "На ревью"; "Approved" -> "Утверждено"
    "Changes Requested" -> "На доработке"; "Rejected" -> "Отклонено"; "Merged" -> "Опубликовано"
    else -> state
}
