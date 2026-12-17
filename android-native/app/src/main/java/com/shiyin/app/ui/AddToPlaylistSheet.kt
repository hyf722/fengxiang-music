package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.data.Playlists
import com.shiyin.app.data.Track
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4

/** 「收藏到歌单」：列出本地歌单，也支持当场新建一个 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AddToPlaylistSheet(track: Track, onDismiss: () -> Unit) {
    val context = LocalContext.current
    val lists by Playlists.items.collectAsState()
    var creating by remember { mutableStateOf(false) }
    var draft by remember { mutableStateOf("") }

    remember { Playlists.ensureLoaded(context); true }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = MaterialTheme.colorScheme.surface,
        dragHandle = { BottomSheetDefaults.DragHandle(color = Line) },
    ) {
        Column(Modifier.fillMaxWidth().navigationBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("添加到歌单", style = MaterialTheme.typography.titleSmall, color = Ink)
                Spacer(Modifier.weight(1f))
                TextButton(onClick = { creating = !creating }) {
                    Text(if (creating) "取消" else "新建", color = Brand, fontSize = 12.sp)
                }
            }
            Box(Modifier.fillMaxWidth().height(0.5.dp).background(Line))

            if (creating) {
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    OutlinedTextField(
                        value = draft,
                        onValueChange = { draft = it },
                        singleLine = true,
                        placeholder = { Text("新歌单名", color = Text4) },
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(Modifier.width(8.dp))
                    TextButton(
                        enabled = draft.isNotBlank(),
                        onClick = {
                            val created = Playlists.create(context, draft, listOf(track))
                            draft = ""
                            creating = false
                            if (created.tracks.isNotEmpty()) onDismiss()
                        },
                    ) { Text("创建", color = Brand) }
                }
            }

            if (lists.isEmpty() && !creating) {
                Text(
                    "还没有本地歌单，点右上「新建」先建一个",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Text4,
                    modifier = Modifier.padding(18.dp),
                )
            }

            LazyColumn(Modifier.heightIn(max = 440.dp)) {
                items(lists, key = { it.id }) { p ->
                    val has = Playlists.contains(p.id, track)
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable(enabled = !has) {
                                Playlists.addTracks(context, p.id, listOf(track))
                                onDismiss()
                            }
                            .padding(horizontal = 18.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            Modifier
                                .size(38.dp)
                                .clip(RoundedCornerShape(8.dp))
                                .background(Brand.copy(alpha = 0.12f)),
                            contentAlignment = Alignment.Center,
                        ) { Text("♪", color = Brand, fontSize = 16.sp) }
                        Spacer(Modifier.width(11.dp))
                        Column(Modifier.weight(1f)) {
                            Text(
                                p.name,
                                style = MaterialTheme.typography.bodyMedium,
                                color = Ink,
                                fontWeight = FontWeight.Medium,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Spacer(Modifier.height(2.dp))
                            Text("${p.tracks.size} 首", style = MaterialTheme.typography.labelSmall, color = Text3)
                        }
                        if (has) {
                            Text("已在歌单", fontSize = 11.sp, color = Text4)
                        }
                    }
                }
            }
        }
    }
}
