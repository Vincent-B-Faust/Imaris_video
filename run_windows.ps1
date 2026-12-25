param(
 [Parameter(Mandatory=$true)][string[]]$InputPath,
 [Parameter(Mandatory=$true)][string]$Output,
 [Parameter(Mandatory=$true)][string]$Scratch,
 [string]$Pattern='*/*.ims',
 [string]$Orientation='',
 [int]$Level=1,[ValidateSet(1,2,4,8,16)][int]$Step=2,[double]$Fps=30,
 [int]$Width=3840,[int]$Height=2160,
 [ValidateSet('auto','libx264','h264_qsv')][string]$Encoder='auto',
 [int]$Threads=6,
 [switch]$DestripeXY,
 [switch]$CleanDirectionLabels,
 [string]$DisplayRotation='',
 [ValidateSet('all','slices','rotation')][string]$Views='all',
 [int]$RotationLevel=3,[double]$RotationSeconds=20,
 [switch]$InspectOnly
)
$ErrorActionPreference='Stop'
$py=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if(-not (Test-Path -LiteralPath $py)){throw 'Initialize the project virtual environment as described in README.md.'}
$argv=@((Join-Path $PSScriptRoot 'imaris_video.py')) + $InputPath + @('--glob',$Pattern,'--output',$Output,'--scratch',$Scratch,'--level',"$Level",'--step',"$Step",'--fps',"$Fps",'--size',"$Width","$Height",'--encoder',$Encoder,'--threads',"$Threads")
$argv+=@('--views',$Views,'--rotation-level',"$RotationLevel",'--rotation-seconds',"$RotationSeconds")
if($Orientation){$argv+=@('--orientation',$Orientation)}
if($DestripeXY){$argv+='--destripe-xy'}
if($CleanDirectionLabels){$argv+='--clean-direction-labels'}
if($DisplayRotation){$argv+=@('--display-rotation',$DisplayRotation)}
if($InspectOnly){$argv+='--inspect-only'}
& $py @argv
exit $LASTEXITCODE
