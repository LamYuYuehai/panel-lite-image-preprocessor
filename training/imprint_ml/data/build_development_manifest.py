"""Build traceable development-only candidates, NEVER a human ground truth set."""
from __future__ import annotations
import argparse,gzip,hashlib,json,sys
from pathlib import Path
import numpy as np
from PIL import Image
from imprint_ml.contracts.annotations import blank_annotation,validate_annotation,validate_dataset_manifest
from imprint_ml.data.prepare_dataset import file_sha256,transform_points

ROOT=Path(__file__).resolve().parents[2]
D=ROOT/'validation/multiview_20261212'
RC=D/'candidate_v145_rc6'

# Explicit diagnostic curation only. These existing stable objects are never
# imported by a production detector, and are not asserted to be human truth.
POSITIVES={1:[2262,2270,2271,2287,2303,2663,3032,3420,3481],2:[30,53,63,293,322,331],3:[30,31]}
NEGATIVE_REVIEWED={1:[2403,2453,2469,2479,2571,2629,2941]}
CENTER_ONLY={3:[23,21]}

def prov(source,actor,evidence,version):return dict(source=source,actor=actor,evidence_ref=evidence,version=version)

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',default=str(Path(__file__).parent/'development'));parser.add_argument('--patch-size',type=int,default=256);args=parser.parse_args(argv)
 out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True);ann_dir=out/'annotations';ann_dir.mkdir(exist_ok=True)
 originals=json.loads((D/'inputs.json').read_text('utf-8'));frozen=json.loads((RC/'manifest.json').read_text('utf-8'))
 if {n:file_sha256(RC/'source'/n)for n in frozen['sourceModules']}!=frozen['sourceModules']:raise ValueError('RC6 source drift')
 photos=[];patches=[];annotation_files=[];source_records={};cases=[];audit=[]
 for pno,source in enumerate(originals,1):
  pid=source['id'];native=RC/'native'/pid
  with gzip.open(native/'model.json.gz','rt',encoding='utf-8')as f:model=json.load(f)
  input_path=ROOT/source['input'];image_path=native/'rectified.png';image=np.asarray(Image.open(image_path).convert('RGB'))
  source_image=np.asarray(Image.open(input_path).convert('RGB'));pixelsha=hashlib.sha256(source_image.tobytes()).hexdigest()
  if pixelsha!=source['orientedRGBPixelSHA256']or model['sourcePixelSHA256']!=pixelsha:raise ValueError('Original source pixel provenance mismatch '+pid)
  encoded_copy=D/'source_jpegs'/f'{pid}.jpg'
  if file_sha256(encoded_copy)!=source['sourceSHA256']:raise ValueError('Encoded source hash mismatch '+pid)
  record=dict(photo_id=pid,panel_id='unknownSamePanel',capture_session_id='unknownCaptureSession',split='development',
    source=dict(path=str(input_path),encoded_path=str(encoded_copy),encoded_original_path=source['source'],encoded_sha256=source['sourceSHA256'],pixel_sha256=pixelsha,
       file_sha256=file_sha256(input_path),encoded_dimensions=source['encodedSize'],upright_dimensions=source['size'],exif_orientation=source['orientation']),
    image_path=str(image_path),image_space='rectified',image_file_sha256=file_sha256(image_path),image_pixel_sha256=hashlib.sha256(image.tobytes()).hexdigest(),
    image_dimensions=[image.shape[1],image.shape[0]],H=model['homography'],H_inverse=model['inverseHomography'],roi_corners=model['roiCorners'],
    rectified_dimensions=[model['width'],model['height']],physical_scale_known=False,coordinate_units='pixels',
    homography_scope='identity full-photo ROI; not a measured panel-corner physical calibration',
    immutable_original=True,annotated_source=bool(model.get('annotatedSource',False)),known_conditions=['development_reused','possible_same_panel']+(['handwritten_ink']if pno==2 else[]),
    classic_reference=dict(candidate='candidate_v145_rc6',core_version=model['version'],model_path=str(native/'model.json.gz'),model_sha256=file_sha256(native/'model.json.gz'),source_modules=frozen['sourceModules'],use='diagnostic pseudo candidates only, never neural image input'))
  photos.append(record);source_records[pid]=record
  doc=blank_annotation(pid,pixelsha,'Classic candidate curation')
  doc['annotation_status']='pseudo_diagnostic_not_human_verified';doc['provenance']=prov('algorithm_pseudo',model['version'],str(native/'model.json.gz'),model['version'])
  rows={c['id']:c for c in model['contours']}
  for ident in POSITIVES.get(pno,[])+CENTER_ONLY.get(pno,[]):
   c=rows[ident];center=c['sourceFittedCenter'];center_only=ident in CENTER_ONLY.get(pno,[]);p=prov('algorithm_pseudo',model['version'],str(native/'model.json.gz')+'#'+c['instanceId'],model['version'])
   points=c['contourPoints']
   instance=dict(instance_id=c['instanceId'],visual_class=c.get('visualClass','unresolved'),physical_role='unknown',missing_kind='none',
     presence=dict(state='present',provenance=p.copy()),center=dict(xy=center,state='candidate',provenance=p.copy()),
     outer=dict(state='unknown'if center_only else'candidate_complete',polygon=None if center_only else points,arcs=[],provenance=p.copy()),
     observed_source_polygon=transform_points(c.get('observedBoundaryPolygon',c['rectifiedPoints']),model['inverseHomography']).tolist(),
     supervision=dict(center=True,foreground=not center_only,boundary=not center_only),
     review_evidence=dict(source='agent_reviewed',actor='Codex visual QA',evidence_ref=str(RC/'native/physical_review'/pid),scope='Source is visibly present; proposed complete boundary remains algorithm pseudo, not independent confirmation'),
     classic_state=dict(boundary_mode=c.get('boundaryMode'),quality=c.get('quality'),review_reasons=c.get('reviewReasons'),accepted_by_algorithm=True,accepted_by_user=False),
     training_policy='pseudo_diagnostic')
   doc['instances'].append(instance)
   xy=np.asarray(c['fittedCenter']);patches.append(dict(patch_id=f'{pid}-{c["instanceId"]}-pseudo',photo_id=pid,x=int(round(xy[0]-args.patch_size/2)),y=int(round(xy[1]-args.patch_size/2)),width=args.patch_size,height=args.patch_size))
  for ident in NEGATIVE_REVIEWED.get(pno,[]):
   c=rows[ident];x,y=c['sourceFittedCenter'];half=4.
   # A small independently viewed central metal region only, not the whole old
   # false polygon: its outskirts may include real neighbouring brown rims.
   poly=[[x-half,y-half],[x+half,y-half],[x+half,y+half],[x-half,y+half]]
   p=prov('agent_reviewed','Codex actual visual review',str(RC/'native/physical_review/photo1/second_eye_visual_review/photo1_pages090_134.json')+'#'+c['instanceId'],'agent-visual-evidence-v1')
   doc['regions'].append(dict(region_id=f'metal-center-review-{c["instanceId"]}',polygon=poly,kind='negative',heads=['center','foreground','boundary'],provenance=p,
      note='Reviewed non-print metal center only; NOT human ground truth or true missing. Nearby/unreviewed pixels stay ignore.',training_policy='pseudo_diagnostic'))
   xy=np.asarray(c['fittedCenter']);patches.append(dict(patch_id=f'{pid}-{c["instanceId"]}-reviewed-metal',photo_id=pid,x=int(round(xy[0]-args.patch_size/2)),y=int(round(xy[1]-args.patch_size/2)),width=args.patch_size,height=args.patch_size))
  validate_annotation(doc,pid,pixelsha);ap=ann_dir/f'{pid}.json';ap.write_text(json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');annotation_files.append(str(ap))
  audit.append(dict(photo_id=pid,human_verified_complete_polygons=0,user_accepted_complete_polygons=0,algorithm_pseudo_instances=len(doc['instances']),agent_reviewed_negative_regions=len(doc['regions']),unreviewed_is_background=False))
  # Difficult-case catalog, stable instance identity retained across versions.
  case_defs=({2403:['specular_metal_gap_false_instance'],2453:['raw_fragment_false_ownership'],2469:['closed_metal_cell_false_instance'],2479:['grid_or_continuous_false_instance'],2571:['reflection_false_instance'],2629:['closed_metal_cell_false_instance'],2941:['unvalidated_outer_final_ownership']}if pno==1 else
    {61:['outside_darker_than_core','unsupported_dp_closure','outer_unknown_position_preserved','shared_separator_mixed_boundary_standard'],63:['metal_tail','high_frequency_boundary_spikes'],219:['shadow','outer_unknown_position_preserved'],293:['reflection_and_dark_body'],238:['source_exclusion_position_only'],272:['source_exclusion_position_only']}if pno==2 else
    {23:['small_class_borrowed_macro_radius','center_moved_outside_source'],21:['small_gray_source_ownscale'],155:['presence_known_outer_unknown']})
  allrows={c['id']:('final',c)for c in model['contours']};allrows.update({c['id']:('outer_review',c)for c in model.get('outerBoundaryReviews',[])})
  for ident,tags in case_defs.items():
   pair=allrows.get(ident)
   if pair is None:
    # This ID may only exist in an earlier run. Keep the lookup clue without
    # inventing its present geometry or treating it as a missing print.
    cases.append(dict(case_id=f'classic-{pid}-historical-{ident:08d}',photo_id=pid,legacy_id_lookup_hint=ident,failure_types=tags,current_state='historical_locator_unresolved',annotation_source='unresolved',human_ground_truth=False,source_ref=record['source'],coordinate_space='source',geometry=None,evidence_ref=str(RC/'native/physical_review'/pid)));continue
   bucket,c=pair;identstable=c['instanceId'];ctr=c.get('sourceFittedCenter',c.get('sourceReviewCenter'))
   cases.append(dict(case_id='classic-'+identstable,instance_id=identstable,photo_id=pid,failure_types=tags,current_bucket=bucket,current_state=c.get('status'),
      annotation_source='agent_reviewed'if pno==1 and ident in NEGATIVE_REVIEWED.get(pno,[])else'algorithm_pseudo',human_ground_truth=False,
      source_ref=record['source'],source_center=ctr,rectified_center=c.get('fittedCenter',c.get('rectifiedReviewCenter')),H=record['H'],H_inverse=record['H_inverse'],
      source_model_ref=record['classic_reference'],current_valid_fields=dict(final_polygon=bucket=='final',source_footprint=bool(c.get('sourceReviewPolygon')or c.get('observedBoundaryPolygon')),partial_arcs=bool(c.get('partialOuterArcs')),formal_area=None,identity_confirmed=False,center_confirmed=False,outer_confirmed=False),
      evidence_ref=str(RC/'native/physical_review'/pid),measurement_scope='Old mathematical result or agent review, not a label for independent accuracy evaluation'))
  del model,image,source_image
 # Historical numeric IDs are namespaced to their ACTUAL saved epoch. They
 # must not be blindly attached to a different current object with that ID.
 rim_file=D/'candidate_v14_rc1/native/independent_visible_rim_comparison.json'
 rim=json.loads(rim_file.read_text('utf-8'));rr=next(r for r in rim['records']if r['case']=='00002075');old=rr['comparison']['actualRC1']
 cases.append(dict(case_id='visible-rim-comparison:00002075',legacy_case_id=rr['case'],legacy_instance_id=old['instanceId'],photo_id='photo1',
   source_center=old['sourceFittedCenter'],failure_types=['bright_core_instead_of_outer_ring','native_branch_skipped_joint_candidate'],annotation_source='agent_reviewed',human_ground_truth=False,
   evidence_ref=str(rim_file),evidence_sha256=file_sha256(rim_file),original_epoch='candidate_v14_rc1',current_state='historical_failure_not_current_ID_assignment',source_ref=source_records['photo1']['source'],
   H=source_records['photo1']['H'],H_inverse=source_records['photo1']['H_inverse'],geometry_use='historical diagnostic only; no replayed polygon is training truth'))
 trace_file=D/'proposed_source_trace/actual_raw_cases.json';traces=json.loads(trace_file.read_text('utf-8'));tr=next(r for r in traces if r['case']=='photo3-148')
 cases.append(dict(case_id=tr['case'],photo_id='photo3',legacy_case_id=tr['case'],source_center=tr['center'],source_observed_area=tr['cv2Area'],
   failure_types=['self_touching_source_trace','zero_area_backtracking_with_real_source','valid_component_deleted_with_invalid_trace'],annotation_source='algorithm_pseudo',human_ground_truth=False,
   evidence_ref=str(trace_file),evidence_sha256=file_sha256(trace_file),current_state='historical_source_trace_not_current_ID_assignment',source_ref=source_records['photo3']['source'],
   H=source_records['photo3']['H'],H_inverse=source_records['photo3']['H_inverse'],geometry_use='actual raw source trace in evidence file; not a confirmed complete outer label'))
 ufile=D/'candidate_v144_rc5/recovery_native/photo2/model.json.gz'
 if ufile.is_file():
  with gzip.open(ufile,'rt',encoding='utf-8')as f:um=json.load(f)
  u=next(c for c in um['contours']if c['id']==484)
  cases.append(dict(case_id='U1073',legacy_case_id='actual-U-source1073',instance_id=u['instanceId'],photo_id='photo2',source_center=u['sourceFittedCenter'],source_observed_area=u['modelArea'],
    failure_types=['handwritten_ink_occlusion','visible_U_source','real_concavity','outer_unknown_partial_only'],annotation_source='agent_reviewed',human_ground_truth=False,
    source_ref=source_records['photo2']['source'],H=um['homography'],H_inverse=um['inverseHomography'],evidence_ref=str(ufile),evidence_sha256=file_sha256(ufile),original_epoch=um['version'],
    current_state='actual_source_partial_not_confirmed_complete_outer',current_valid_fields=dict(center_candidate=True,partial_visible_source=True,complete_foreground=False,final_area=None),
    geometry_use='Do not close unknown U exterior, infer missing print or train a full filled outer mask'))
  del um
 manifest=dict(schema_version='imprint-dataset-v1',dataset_version='development-pseudo-v1',training_policy='pseudo_diagnostic',photos=photos,patches=patches,annotation_files=annotation_files,
   groups=[dict(panel_id='unknownSamePanel',split='development',photo_ids=[p['photo_id']for p in photos],grouping_basis='Same panel cannot be excluded; conservative single development group')],
   independent_test_available=False,formal_metrics=None,label_policy='No traced human polygon approval. All supervised samples are explicit diagnostic pseudo/agent-reviewed material; every unlabeled pixel is ignore.',
   neural_task_source=str(Path('C:/Users/41892/Downloads/CODEX_Imprint_Neural_Transition_Task_zh.md')),classic_manifest_sha256=file_sha256(RC/'manifest.json'))
 validate_dataset_manifest(manifest);(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 catalog=dict(schema_version='imprint-case-catalog-v1',cases=cases,known_failure_categories=sorted({tag for c in cases for tag in c['failure_types']}),classical_math_is_pseudo_only=True,formal_metrics=None)
 (out/'case_catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
 audit_report=dict(schema_version='imprint-label-provenance-audit-v1',photos=audit,human_verified_complete_polygons=0,user_accepted_complete_polygons=0,
   reviewed_evidence=[str(D/'inputs.json'),str(RC/'manifest.json'),str(RC/'native/physical_review'),str(ROOT/'reference_handoff')],
   finding='No traceable per-polygon explicit human approval record was found in the reviewed available artifacts. A historical algorithm accepted polygon or screenshot titled accepted version is not such a record.',
   formal_evaluation_available=False,formal_metrics=None,search_scope='Available task/source/reference and actual saved development-output records; not a claim about all external user records.')
 (out/'label_provenance_audit.json').write_text(json.dumps(audit_report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(dict(manifest=str(out/'manifest.json'),photos=len(photos),patches=len(patches),cases=len(cases),failure_categories=len(catalog['known_failure_categories']),formal_metrics=None),indent=2))
 return 0
if __name__=='__main__':raise SystemExit(main())
