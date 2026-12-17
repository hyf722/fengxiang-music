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
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.player.PlayerHolder
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Line
import com.shiyin.app.ui.theme.Text3
import com.shiyin.app.ui.theme.Text4

/**
 * 播放队列面板。网页端右侧有常驻队列，手机没这个空间，改成底部弹层。
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QueueSheet(onDismiss: () -> Unit) {
    val context = LocalContext.current
    val queue by PlayerHolder.queueFlow.collectAsState()
    val index by PlayerHolder.indexFlow.collectAsState()
    val current by PlayerHolder.current.collectAsState()
    val playing by PlayerHolder.playing.collectAsState()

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
                Text("播放队列", style = MaterialTheme.typography.titleSmall, color = Ink)
                Spacer(Modifier.weight(1f))
                Text("${queue.size} 首", style = MaterialTheme.typography.labelSmall, color = Text4)
            }
            Box(Modifier.fillMaxWidth().height(0.5.dp).background(Line))

            if (queue.isEmpty()) {
                Text(
                    "还没有播放内容",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Text4,
                    modifier = Modifier.padding(18.dp),
                )
                return@Column
            }

            LazyColumn(Modifier.heightIn(max = 520.dp)) {
                itemsIndexed(queue) { i, t ->
                    val isCurrent = t.id == current?.id
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable {
                                PlayerHolder.jumpTo(context, i)
                                onDismiss()
                            }
                            .padding(horizontal = 18.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            if (isCurrent) "♪" else "${i + 1}",
                            fontSize = 12.sp,
                            color = if (isCurrent) Brand else Text4,
                            modifier = Modifier.width(26.dp),
                        )
                        Column(Modifier.weight(1f)) {
                            Text(
                                t.title,
                                style = MaterialTheme.typography.bodyMedium,
                                color = if (isCurrent) Brand else Ink,
                                fontWeight = if (isCurrent) FontWeight.Medium else FontWeight.Normal,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Spacer(Modifier.height(2.dp))
                            Text(
                                t.artists,
                                style = MaterialTheme.typography.labelSmall,
                                color = Text3,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        if (isCurrent && playing) {
                            Spacer(Modifier.width(8.dp))
                            Text("播放中", fontSize = 10.sp, color = Brand)
                        }
                    }
                }
            }
        }
    }
}
