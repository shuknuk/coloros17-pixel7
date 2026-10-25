#!/usr/bin/env python3
"""Load the local UI-caption adapter after Breeno's English assets are attached."""
from patch_pixel_oppo_app_brand import main

INJECTION = '''
    new-instance v0, Ldalvik/system/PathClassLoader;
    const-string v1, "/system_ext/framework/pixel-breeno-captions.jar"
    invoke-virtual {p1}, Landroid/app/Application;->getClassLoader()Ljava/lang/ClassLoader;
    move-result-object v2
    invoke-direct {v0, v1, v2}, Ldalvik/system/PathClassLoader;-><init>(Ljava/lang/String;Ljava/lang/ClassLoader;)V
    const-string v1, "dev.coloros.panther.BreenoCaptions"
    invoke-virtual {v0, v1}, Ljava/lang/ClassLoader;->loadClass(Ljava/lang/String;)Ljava/lang/Class;
    move-result-object v0
    const/4 v1, 0x1
    new-array v2, v1, [Ljava/lang/Class;
    const-class v3, Landroid/app/Application;
    const/4 v4, 0x0
    aput-object v3, v2, v4
    const-string v3, "install"
    invoke-virtual {v0, v3, v2}, Ljava/lang/Class;->getMethod(Ljava/lang/String;[Ljava/lang/Class;)Ljava/lang/reflect/Method;
    move-result-object v0
    new-array v1, v1, [Ljava/lang/Object;
    aput-object p1, v1, v4
    const/4 v2, 0x0
    invoke-virtual {v0, v2, v1}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
'''

if __name__ == '__main__':
    main(jar_sha='61d19b9b7f9778a7fb4347cdd27a0cfc7ad2e1522ccdbc41911c21fb6fe629fa',
         class_sha='b647d6a1ca6c3ee60500adc687ede148a9ceda69b7972230ff77b6719cb435be',
         hook='hookApplication', parameter='Landroid/app/Application;', parameter_name='app',
         locals_before=8, locals_after=8, injection=INJECTION,
         injection_anchor=('    const-string v0, "PixelBreenoAssets"\n\n'
                           '    const-string v1, "English asset layer attached"\n'),
         packages=('com.heytap.speechassist',), description=__doc__,
         scope={'caption_adapter': '/system_ext/framework/pixel-breeno-captions.jar',
                'only_after_english_assets_attached': True, 'editable_text_modified': False})
