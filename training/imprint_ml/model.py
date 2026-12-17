"""A shared encoder, three heads. No class/uncertainty head without labels."""
import torch,io,hashlib
from pathlib import Path
from torch import nn
from torch.nn import functional as F
from .common import ARCHITECTURE, HEADS,LABEL_CONTRACT

class Block(nn.Sequential):
    def __init__(self,a,b):
        super().__init__(nn.Conv2d(a,b,3,padding=1),nn.GroupNorm(4,b),nn.ReLU(),
                         nn.Conv2d(b,b,3,padding=1),nn.GroupNorm(4,b),nn.ReLU())

class ImprintUNet(nn.Module):
    architecture=ARCHITECTURE
    def __init__(self):
        super().__init__()
        self.enc1=Block(3,24);self.enc2=Block(24,48);self.enc3=Block(48,96)
        self.bottom=Block(96,192)
        self.dec3=Block(192+96,96);self.dec2=Block(96+48,48);self.dec1=Block(48+24,24)
        self.heads=nn.ModuleDict({h:nn.Conv2d(24,1,1) for h in HEADS})
    def forward(self,x):
        a=self.enc1(x);b=self.enc2(F.max_pool2d(a,2));c=self.enc3(F.max_pool2d(b,2))
        z=self.bottom(F.max_pool2d(c,2))
        z=self.dec3(torch.cat([F.interpolate(z,size=c.shape[-2:],mode='bilinear',align_corners=False),c],1))
        z=self.dec2(torch.cat([F.interpolate(z,size=b.shape[-2:],mode='bilinear',align_corners=False),b],1))
        z=self.dec1(torch.cat([F.interpolate(z,size=a.shape[-2:],mode='bilinear',align_corners=False),a],1))
        return {h:self.heads[h](z) for h in HEADS}

class ProbabilityWrapper(nn.Module):
    def __init__(self,model): super().__init__();self.model=model
    def forward(self,rgb):
        result=self.model(rgb)
        return tuple(torch.sigmoid(result[h]) for h in HEADS)

def load_checkpoint(path,device='cpu'):
    blob=Path(path).read_bytes()
    checkpoint=torch.load(io.BytesIO(blob),map_location=device,weights_only=True)
    steps=checkpoint.get('trainedSteps')
    if checkpoint.get('architecture')!=ARCHITECTURE or type(steps) is not int or steps<1:
        raise ValueError('An actually trained, compatible checkpoint is required')
    if checkpoint.get('input_normalization')!='uint8_rgb_div255': raise ValueError('Unknown normalization')
    if checkpoint.get('label_contract')!=LABEL_CONTRACT or checkpoint.get('heads')!=list(HEADS):raise ValueError('Incompatible label contract or output head order')
    if checkpoint.get('training_policy') not in ('pseudo_diagnostic','verified_supervision','mixed_sources_diagnostic'):raise ValueError('Unknown training provenance policy')
    model=ImprintUNet().to(device);model.load_state_dict(checkpoint['model']);model.eval()
    checkpoint['_loaded_checkpoint_sha256']=hashlib.sha256(blob).hexdigest()
    return model,checkpoint
