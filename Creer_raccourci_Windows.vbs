Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dossier = fso.GetParentFolderName(WScript.ScriptFullName)
bureau = sh.SpecialFolders("Desktop")
Set lnk = sh.CreateShortcut(bureau & "\CW Word Trainer.lnk")
lnk.TargetPath = dossier & "\Lancer_CW_Word_Trainer.pyw"
lnk.WorkingDirectory = dossier
lnk.IconLocation = dossier & "\icone\icone.ico"
lnk.Description = "CW Word Trainer"
lnk.Save
MsgBox "Le raccourci CW Word Trainer a ete cree sur le Bureau.", 64, "CW Word Practice"
