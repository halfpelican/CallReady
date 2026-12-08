package au.com.callready

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.ui.Modifier
import au.com.callready.ui.auth.AuthRootRoute
import au.com.callready.ui.theme.CallReadyTheme
import dagger.hilt.android.AndroidEntryPoint

/** Single activity. [AndroidEntryPoint] lets Hilt supply ViewModels to its Compose content. */
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            CallReadyTheme {
                Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->
                    AuthRootRoute(modifier = Modifier.padding(innerPadding))
                }
            }
        }
    }
}
