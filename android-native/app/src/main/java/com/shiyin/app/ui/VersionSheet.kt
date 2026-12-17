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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.data.Track
import com.shiyin.app.data.Versions
import com.shiyin.app.player.Playback
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4
import kotlinx.coroutines.launch

/**
 * 版本选择面板：同一首歌的 Live / 伴奏 / 翻唱 等版本列在一起。
 * 分组规则见 data/Versions.kt，和网页端一致。
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VersionSheet(track: Track, pool: List<Track>, onDismiss: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val versions = remember(track, pool) { Versions.versionsOf(track, pool) }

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
                Column(Modifier.weight(1f)) {
                    Text("选择版本", style = MaterialTheme.typography.titleSmall, color = Ink)
                    Spacer(Modifier.height(2.dp))
                    Text(
                        "${Versions.baseTitle(track.title)} · ${versions.size} 个版本",
                        style = MaterialTheme.typography.labelSmall,
                        color = Text4,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            Box(Modifier.fillMaxWidth().height(0.5.dp).background(Line))

            LazyColumn(Modifier.heightIn(max = 460.dp)) {
                items(versions, key = { it.track.id }) { v ->
                    val current = v.track.id == track.id
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable {
                                onDismiss()
                                if (!current) {
                                    scope.launch { Playback.play(context, v.track, pool) }
                                }
                            }
                            .padding(horizontal = 18.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    v.label,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = if (current) Brand else Ink,
                                    fontWeight = if (current) FontWeight.Medium else FontWeight.Normal,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f, fill = false),
                                )
                                if (v.track.lossless) {
                                    Spacer(Modifier.width(6.dp))
                                    Text("SQ", fontSize = 9.sp, color = Brand, fontWeight = FontWeight.Bold)
                                }
                            }
                            Spacer(Modifier.height(2.dp))
                            Text(
                                v.track.artists,
                                style = MaterialTheme.typography.labelSmall,
                                color = Text3,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Spacer(Modifier.width(10.dp))
                        Text(
                            if (current) "当前" else v.track.durationText,
                            fontSize = 11.sp,
                            color = if (current) Brand else Text4,
                        )
                    }
                }
            }
        }
    }
}
