package com.shiyin.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Explore
import androidx.compose.material.icons.rounded.LibraryMusic
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shiyin.app.ui.theme.Brand
import com.shiyin.app.ui.theme.Ink
import com.shiyin.app.ui.theme.Text4

/**
 * 底部导航，照汽水 App 的形态：五项，中间是圆形播放键。
 *
 * 汽水那边中间是「音乐」（点进全屏播放器），两边是发现/听抖音/会员/我的；
 * 我们去掉了会员，把听抖音换成搜索，多出来一席给歌单。
 */
@Composable
fun SodaBottomBar(
    selected: String,
    playing: Boolean,
    onSelect: (String) -> Unit,
    onOpenPlayer: () -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.background.copy(alpha = 0.96f))
            .navigationBarsPadding()
            .padding(horizontal = 10.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        TabItem("发现", Icons.Rounded.Explore, selected == "home") { onSelect("home") }
        TabItem("搜索", Icons.Rounded.Search, selected == "search") { onSelect("search") }

        // 中间：汽水那样的白圈播放键（未播放时透明，播放中显示暂停）
        Box(
            Modifier
                .size(52.dp)
                .clip(CircleShape)
                .border(1.5.dp, Color.White, CircleShape)
                .clickable { onOpenPlayer() },
            Alignment.Center,
        ) {
            Icon(
                Icons.Rounded.MusicNote,
                contentDescription = "打开播放器",
                tint = Color.White,
                modifier = Modifier.size(24.dp),
            )
            if (playing) {
                Box(
                    Modifier
                        .align(Alignment.TopEnd)
                        .padding(top = 7.dp, end = 7.dp)
                        .size(6.dp)
                        .background(Brand, CircleShape),
                )
            }
        }

        TabItem("歌单", Icons.Rounded.LibraryMusic, selected == "library") { onSelect("library") }
        TabItem("我的", Icons.Rounded.Person, selected == "mine") { onSelect("mine") }
    }
}

@Composable
private fun TabItem(
    label: String,
    icon: ImageVector,
    active: Boolean,
    onClick: () -> Unit,
) {
    Column(
        Modifier
            .clickable(onClick = onClick)
            .padding(horizontal = 8.dp, vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(
            icon,
            contentDescription = label,
            tint = if (active) Ink else Text4,
            modifier = Modifier.size(21.dp),
        )
        Text(
            label,
            fontSize = 10.sp,
            color = if (active) Ink else Text4,
            fontWeight = if (active) FontWeight.Medium else FontWeight.Normal,
        )
    }
}
