import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val localProps = Properties().apply {
    val file = rootProject.file("local.properties")
    if (file.exists()) FileInputStream(file).use { load(it) }
}
val releaseStorePassword = localProps.getProperty("shiyin.storePassword")
    ?: System.getenv("SHIYIN_STORE_PASSWORD").orEmpty()
val releaseKeyPassword = localProps.getProperty("shiyin.keyPassword")
    ?: System.getenv("SHIYIN_KEY_PASSWORD").orEmpty()
val releaseStoreFile = localProps.getProperty("shiyin.storeFile")
    ?: System.getenv("SHIYIN_STORE_FILE")
    ?: "../../android/shiyin.keystore"
val releaseKeyAlias = localProps.getProperty("shiyin.keyAlias")
    ?: System.getenv("SHIYIN_KEY_ALIAS")
    ?: "shiyin"

android {
    namespace = "com.shiyin.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.shiyin.app"
        minSdk = 26
        targetSdk = 34
    versionCode = 4
    versionName = "2.3.0"
        resourceConfigurations += listOf("zh", "en")
    }

    signingConfigs {
        create("release") {
            // 发布签名文件与口令只能通过环境变量/未提交的 local.properties 提供。
            storeFile = file(releaseStoreFile)
            storePassword = releaseStorePassword
            keyAlias = releaseKeyAlias
            keyPassword = releaseKeyPassword
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.getByName("release")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
        debug { }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }

    composeOptions {
        kotlinCompilerExtensionVersion = "1.5.14"
    }

    packaging {
        resources.excludes += setOf(
            "/META-INF/{AL2.0,LGPL2.1}",
            "META-INF/DEPENDENCIES",
        )
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    // 单元测试里要有真的 org.json（android.jar 里的是抛异常的桩）
    testImplementation("org.json:json:20240303")

    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.2")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.2")

    val composeBom = platform("androidx.compose:compose-bom:2024.06.00")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    // 发现页下拉刷新（Material3 1.2 还没有 PullToRefreshBox）
    implementation("androidx.compose.material:material")
    implementation("androidx.compose.material:material-icons-extended")

    // 图片加载（封面走服务器中转，需要带 Cookie）
    implementation("io.coil-kt:coil-compose:2.6.0")

    // 音频播放 + 后台/锁屏控制
    implementation("androidx.media3:media3-exoplayer:1.3.1")
    implementation("androidx.media3:media3-session:1.3.1")

    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")

    debugImplementation("androidx.compose.ui:ui-tooling")
}
